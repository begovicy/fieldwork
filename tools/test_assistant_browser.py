"""Run the local model and capture the actual review-and-execute workflow."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import json,sys,subprocess
from playwright.sync_api import sync_playwright,expect
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from fieldwork.server import Server
from fieldwork.workspace import Workspace
def main():
    with TemporaryDirectory() as td, Server(("127.0.0.1",0),Workspace(Path(td)/"db.sqlite3")) as s:
        t=Thread(target=s.serve_forever,daemon=True);t.start()
        try:
            with sync_playwright() as p:
                b=p.chromium.launch(channel="chrome",headless=True)
                page=b.new_page(viewport={"width":1440,"height":1100})
                errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(f"http://127.0.0.1:{s.server_port}")
                expect(page.locator("#status")).to_have_text("Ready.")
                page.click("#demo")
                expect(page.locator("#status")).to_have_text("Query completed.")
                original=page.locator("#result").inner_text()
                page.locator("#assistant-panel summary").click()
                page.fill("#assistant-question","Show total solar_kwh by site_id from readings, highest first")
                def frame(i):
                    page.screenshot(path=str(Path(td)/f"{i:03d}.png"),animations="disabled",full_page=True)
                frame(0)
                page.click("#assistant-propose")
                expect(page.locator("#assistant-status")).to_contain_text("Draft ready.",timeout=90000)
                assert page.locator("#result").inner_text()==original
                frame(1)
                page.click("#run")
                expect(page.locator("#status")).to_have_text("Query completed.")
                rows=[r.locator("td").all_inner_texts() for r in page.locator("#result tbody tr").all()]
                assert rows==[["S04","2512.5"],["S02","1969.4"],["S01","1144.5"],["S03","863.5"]],rows
                frame(2)
                page.screenshot(path=str(ROOT/"docs/assistant.png"),full_page=True)
                report={"model":"qwen2.5-coder:7b","question":page.locator("#assistant-question").input_value(),"plan":json.loads(page.locator("#assistant-plan").inner_text()),"sql":page.locator("#sql").input_value(),"rows":rows,"manual_execution":True,"page_errors":errors}
                assert not errors
                (ROOT/"docs/assistant-evidence.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")
                # Hold the three actual captured states for a readable walkthrough.
                subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-framerate","1/2","-i",str(Path(td)/"%03d.png"),"-vf","scale=1000:-2,fps=8","-c:v","libx264","-pix_fmt","yuv420p",str(ROOT/"docs/assistant.mp4")],check=True)
                subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(ROOT/"docs/assistant.mp4"),"-filter_complex","fps=4,split[a][b];[a]palettegen[p];[b][p]paletteuse","-loop","0",str(ROOT/"docs/assistant.gif")],check=True)
                b.close()
                print("Local AI proposal, manual execution and expected results verified.")
        finally:s.shutdown();t.join()
if __name__=="__main__":main()
