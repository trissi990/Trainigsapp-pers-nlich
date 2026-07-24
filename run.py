"""
Startpunkt der App. Einfach ausfuehren mit:  python run.py
(oder per Doppelklick auf start_windows.bat)
"""
import uvicorn

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=False)
