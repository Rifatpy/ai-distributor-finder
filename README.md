# AI Distributor Finder

A desktop Python application with a Tkinter GUI that automates company research by scraping Google AI Overviews and using a local LLM (Ollama) to classify distributor status and extract flagship brand names.

## Features

* **Desktop GUI:** Built with Tkinter, featuring a file browser for input lists, start/stop controls, and a live dark-themed terminal log.
* **Undetected Web Scraping:** Uses SeleniumBase in Undetected-Chromium (`uc=True`) mode to query Google Search for each company.
* **CAPTCHA & Block Handling:** Automatically detects Google traffic blocks or CAPTCHAs via URL redirects and DOM selectors, pausing execution for up to 10 minutes so you can solve them manually in the browser.
* **Local AI Structured Extraction:** Connects to a local Ollama instance (`qwen2.5:3b`) using `instructor` and `pydantic` to enforce structured outputs:
  * **Distributor Status:** Strictly classified as `Official Distributor`, `Unofficial Distributor`, or `No`.
  * **Main Brand Name:** Extracts the primary/flagship brand name or defaults to `Unknown`.
* **Incremental CSV Export:** Appends each processed company's results directly to `output.csv` in real time so progress is preserved if stopped early.

## Prerequisites

* Python 3.9 or higher
* Google Chrome installed (used by SeleniumBase)
* [Ollama](https://ollama.com/) installed and running locally on `http://localhost:11434`

## Installation

1. **Install Python dependencies:**
   ```bash
   pip install seleniumbase beautifulsoup4 pydantic instructor openai
   ```
   *(Optional: install `pandas` and `openpyxl` if you plan to export to `.xlsx`.)*

2. **Pull the required Ollama model:**
   ```bash
   ollama pull qwen2.5:3b
   ```

3. **Start the Ollama server** (if not already running in the background):
   ```bash
   ollama serve
   ```

## Usage

1. Prepare a plain text file (such as `input.txt`) with one company name per line.
2. Run the application:
   ```bash
   python main_2.py
   ```
3. Click **Browse** to select your `.txt` input file.
4. Click **Start Scraping** to launch the browser and begin processing.
5. If a Google CAPTCHA appears, solve it manually in the open browser window—the scraper will automatically resume once the search results load.
6. View the extracted results in `output.csv` with the following columns:
   * `Company Name`
   * `Distributor Status`
   * `Main Brand Name`

## Project Structure

* `main_2.py`: Main application script containing the Tkinter GUI, SeleniumBase scraper, CAPTCHA handler, and Ollama/Instructor AI agents.
* `input.txt`: Sample list of company names to process (one per line).
* `output.csv`: Generated output file storing the classified distributor status and extracted brand names.

## Disclaimer

This tool is intended for educational and research purposes. Automated scraping of search engines may violate their Terms of Service; use responsibly and respect rate limits.