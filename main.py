import os
import sys
import time
import csv
import threading
import urllib.parse
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from bs4 import BeautifulSoup
from seleniumbase import SB
from pydantic import BaseModel, Field
from typing import Literal
import instructor
from openai import OpenAI

# ==========================================
# 1. AI AGENT SCHEMA DEFINITIONS (Pydantic)
# ==========================================

class DistributorDecision(BaseModel):
    distributor_status: Literal["Official Distributor", "Unofficial Distributor", "No"] = Field(
        ..., 
        description="Determine if the company is an official distributor, unofficial distributor, or not a distributor ('No') based on the text context."
    )

class BrandExtraction(BaseModel):
    main_brand_name: str = Field(
        ..., 
        description="Extract the primary/flagship brand name of the company. If not mentioned or unclear, strictly return 'Unknown'."
    )

# ==========================================
# 2. MAIN APPLICATION AND GUI LAYER
# ==========================================

class LocalAiScraperApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Local AI Distributor Scraper")
        self.root.geometry("800x600")
        
        # Thread controls
        self.stop_event = threading.Event()
        self.scraper_thread = None
        
        # Paths
        self.input_file = ""
        self.output_file = ""
        
        # Initialize Local Instructor Client pointing to Ollama
        self.ai_client = instructor.from_openai(
            OpenAI(base_url="http://localhost:11434/v1", api_key="ollama"),
            mode=instructor.Mode.JSON
        )
        
        self.setup_ui()
        
    def setup_ui(self):
        # Configuration Frame
        config_frame = ttk.LabelFrame(self.root, text=" Configuration & Paths ", padding=10)
        config_frame.pack(fill="x", padx=15, pady=10)
        
        # Input File Selection
        ttk.Label(config_frame, text="Input File (txt):").grid(row=0, column=0, sticky="w", pady=5)
        self.input_entry = ttk.Entry(config_frame, width=50)
        self.input_entry.grid(row=0, column=1, padx=5, pady=5)
        ttk.Button(config_frame, text="Browse", command=self.browse_input).grid(row=0, column=2, padx=5, pady=5)
        
        # Control Buttons
        btn_frame = ttk.Frame(self.root, padding=5)
        btn_frame.pack(fill="x", padx=15)
        
        self.start_btn = ttk.Button(btn_frame, text="▶ Start Scraping", command=self.start_scraping)
        self.start_btn.pack(side="left", padx=5)
        
        self.stop_btn = ttk.Button(btn_frame, text="⏹ Stop", command=self.stop_scraping, state="disabled")
        self.stop_btn.pack(side="left", padx=5)
        
        # Log/Terminal Screen Window
        log_frame = ttk.LabelFrame(self.root, text=" Terminal Output / Progress Log ", padding=10)
        log_frame.pack(fill="both", expand=True, padx=15, pady=10)
        
        self.terminal = tk.Text(log_frame, wrap="word", background="#1e1e1e", foreground="#ffffff", font=("Courier", 10))
        self.terminal.pack(fill="both", expand=True, side="left")
        
        scrollbar = ttk.Scrollbar(log_frame, command=self.terminal.yview)
        scrollbar.pack(fill="y", side="right")
        self.terminal.config(yscrollcommand=scrollbar.set)
        
        self.log("[SYSTEM] GUI Initialized. Awaiting input files...")

    def log(self, text):
        self.terminal.insert(tk.END, f"{text}\n")
        self.terminal.see(tk.END)

    def browse_input(self):
        filename = filedialog.askopenfilename(filetypes=[("Text files", "*.txt")])
        if filename:
            self.input_entry.delete(0, tk.END)
            self.input_entry.insert(0, filename)
            self.input_file = filename

    def browse_output(self):
        filename = filedialog.asksaveasfilename(filetypes=[("CSV files", "*.csv"), ("Excel files", "*.xlsx")])
        if filename:
            self.output_entry.delete(0, tk.END)
            self.output_entry.insert(0, filename)
            self.output_file = filename

    def start_scraping(self):
        self.input_file = self.input_entry.get().strip()
        self.output_file = "output.csv"
        
        if not self.input_file or not os.path.exists(self.input_file):
            messagebox.showerror("Error", "Please select a valid input text file.")
            return
        if not self.output_file:
            messagebox.showerror("Error", "Please define a destination path for the output file.")
            return
            
        self.stop_event.clear()
        self.start_btn.config(state="disabled")
        self.stop_btn.config(state="normal")
        
        self.scraper_thread = threading.Thread(target=self.run_scraper, daemon=True)
        self.scraper_thread.start()

    def stop_scraping(self):
        self.log("\n[SYSTEM] Cancellation request received. Safely stopping processes...")
        self.stop_event.set()

    def reset_ui_state(self):
        self.start_btn.config(state="normal")
        self.stop_btn.config(state="disabled")

    # ==========================================
    # 3. PARSING & SCRAPER BRAIN
    # ==========================================

    def get_ai_overview_text(self, soup):
        ai_content = soup.find('div', id='m-x-content')
        if ai_content:
            return ai_content.get_text(separator=' ', strip=True)
            
        ai_heading = soup.find(string=lambda t: t and 'AI Overview' in t)
        if ai_heading:
            parent = ai_heading.find_parent('div', class_='s7d4ef')
            if not parent:
                parent = ai_heading.parent.parent.parent
            if parent:
                return parent.get_text(separator=' ', strip=True)
                
        return ""

    def handle_captcha_and_wait(self, sb):
        """
        Checks for Captchas using URL redirection and explicit DOM selectors.
        Waits up to 10 minutes for manual intervention if blocked.
        """
        # Google redirects to '/sorry/index' when triggering a CAPTCHA or traffic block
        captcha_url_indicators = ["/sorry/index", "google.com/sorry", "recaptcha", "consent.google.com"]
        
        # Explicit DOM selectors for actual verification boxes (prevents false positives from page text)
        captcha_dom_selectors = [
            'form#captcha-form',
            'iframe[src*="recaptcha"]',
            'div#recaptcha',
            'div.g-recaptcha',
            'div[id*="captcha"]'
        ]
        
        captcha_status = 0
        for _ in range(600):  # 10 minutes split into 1-second intervals
            if self.stop_event.is_set():
                return False
            
            # 1. Primary Check: Detect URL redirect
            current_url = sb.get_current_url().lower()
            url_blocked = any(indicator in current_url for indicator in captcha_url_indicators)
            
            # 2. Secondary Check: Detect physical DOM elements (in case of in-page overlay)
            dom_blocked = False
            for selector in captcha_dom_selectors:
                if sb.is_element_present(selector):
                    dom_blocked = True
                    break
            
            # If either check hits, pause and wait for the user to solve it
            if (url_blocked or dom_blocked) and captcha_status == 0:
                self.log("[ALERT] Captcha/Traffic block detected via URL/DOM! Please solve it manually in the browser...")
                time.sleep(1)
            else:
                # No block detected; break the loop and proceed
                break
                
        # Now dynamically wait specifically for search elements or AI summaries to finish rendering
        try:
            sb.wait_for_element_present("div#search, div#m-x-content, div.s7d4ef", timeout=15)
            return True
        except Exception:
            self.log("[INFO] Finished waiting. Standard results page loaded.")
            return True

    def run_ai_distributor_agent(self, context, query):
        """Pydantic-enforced AI query processing for Distributor state"""
        try:
            response = self.ai_client.chat.completions.create(
                model="qwen2.5:3b",
                response_model=DistributorDecision,
                messages=[
                    {"role": "system", "content": "You are a data validation expert. Evaluate text based on standard classification parameters."},
                    {"role": "user", "content": f"Text Context:\n{context}\n\nQuery: {query}"}
                ]
            )
            return response.distributor_status
        except Exception as e:
            self.log(f"[AI AGENT ERROR] Failed structured output parse: {e}")
            return "No"

    def run_ai_brand_agent(self, context, query):
        """Pydantic-enforced AI query processing for Brand names"""
        try:
            response = self.ai_client.chat.completions.create(
                model="qwen2.5:3b",
                response_model=BrandExtraction,
                messages=[
                    {"role": "system", "content": "You are a precise data extraction agent. Pull exact naming definitions without extra wording."},
                    {"role": "user", "content": f"Text Context:\n{context}\n\nQuery: {query}"}
                ]
            )
            return response.main_brand_name
        except Exception as e:
            self.log(f"[AI AGENT ERROR] Failed structured output parse: {e}")
            return "Unknown"

    def save_data(self, data):
        """Dynamically appends fields into CSV or Excel formats"""
        file_exists = os.path.isfile(self.output_file)
        headers = ["Company Name", "Distributor Status", "Main Brand Name"]
        
        if self.output_file.endswith(".xlsx"):
            import pandas as pd
            df_new = pd.DataFrame([data])
            if file_exists:
                try:
                    df_old = pd.read_excel(self.output_file)
                    df_combined = pd.concat([df_old, df_new], ignore_index=True)
                    df_combined.to_excel(self.output_file, index=False)
                except Exception:
                    df_new.to_excel(self.output_file, index=False)
            else:
                df_new.to_excel(self.output_file, index=False)
        else:
            with open(self.output_file, mode="a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=headers)
                if not file_exists:
                    writer.writeheader()
                writer.writerow(data)

    def run_scraper(self):
        try:
            with open(self.input_file, 'r', encoding='utf-8') as f:
                companies = [line.strip() for line in f if line.strip()]
        except Exception as e:
            self.log(f"[ERROR] Failed reading input file: {e}")
            self.root.after(0, self.reset_ui_state)
            return

        self.log(f"[SYSTEM] Loaded {len(companies)} company identities. Launching Chromium Instance via SeleniumBase...")

        try:
            # Launch Undetected-Chromium browser local node context
            with SB(uc=True, headless=False) as sb:
                for company in companies:
                    if self.stop_event.is_set(): 
                        break
                    
                    self.log(f"\n--- Processing: {company} ---")
                    
                    company_data = {
                        "Company Name": company,
                        "Distributor Status": "No",
                        "Main Brand Name": "Unknown"
                    }

                    # ==========================================
                    # SEARCH 1: Distributor Query
                    # ==========================================
                    dist_query = f"is {company} an official distributor?"
                    self.log(f"[SEARCH] Querying: '{dist_query}'")
                    sb.open(f"https://www.google.com/search?q={urllib.parse.quote(dist_query)}&hl=en&gl=us")
                    
                    if not self.handle_captcha_and_wait(sb): 
                        break
                    
                    soup_1 = BeautifulSoup(sb.get_page_source(), 'html.parser')
                    ai_text_1 = self.get_ai_overview_text(soup_1)
                    
                    if ai_text_1:
                        self.log(f"[INFO] AI Overview detected. Analyzing data payload...")
                        status = self.run_ai_distributor_agent(ai_text_1, dist_query)
                        company_data["Distributor Status"] = status
                        self.log(f"[RESULT] Decision: {status}")
                    else:
                        self.log("[WARN] Google AI Overview box not triggered for this search query.")
                    
                    if self.stop_event.is_set(): 
                        break
                    time.sleep(2)  # Defensive anti-bot pacing delay

                    # ==========================================
                    # SEARCH 2: Main Brand Query
                    # ==========================================
                    brand_query = f"{company} main brand name"
                    self.log(f"[SEARCH] Querying: '{brand_query}'")
                    sb.open(f"https://www.google.com/search?q={urllib.parse.quote(brand_query)}&hl=en&gl=us")
                    
                    if not self.handle_captcha_and_wait(sb): 
                        break
                    
                    soup_2 = BeautifulSoup(sb.get_page_source(), 'html.parser')
                    ai_text_2 = self.get_ai_overview_text(soup_2)
                    
                    if ai_text_2:
                        self.log(f"[INFO] AI Overview detected. Extracting target brand identity...")
                        brand_name = self.run_ai_brand_agent(ai_text_2, brand_query)
                        company_data["Main Brand Name"] = brand_name
                        self.log(f"[RESULT] Extracted: {brand_name}")
                    else:
                        self.log("[WARN] Google AI Overview box not triggered for this search query.")

                    # Committing row data output
                    self.save_data(company_data)
                    self.log(f"[SUCCESS] Row successfully written to disk for: {company}")
                    
                    # Inter-company processing rest step
                    for _ in range(3):
                        if self.stop_event.is_set(): 
                            break
                        time.sleep(1)

        except Exception as e:
            self.log(f"[CRITICAL ERROR] Execution cycle crashed: {e}")

        if self.stop_event.is_set():
            self.log("\n[SYSTEM] Run Terminated safely by user context request.")
        else:
            self.log("\n[SYSTEM] Run Completed successfully.")
            
        self.root.after(0, self.reset_ui_state)

# ==========================================
# 4. RUN SYSTEM INITIALIZATION ENTRYPOINT
# ==========================================
if __name__ == "__main__":
    root = tk.Tk()
    app = LocalAiScraperApp(root)
    root.mainloop()