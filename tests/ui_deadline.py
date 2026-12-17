import os
from pathlib import Path

from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(
        executable_path=os.getenv("AXIOM_BROWSER"), headless=True
    )
    page = browser.new_page()
    page.set_content(Path("index.html").read_text("utf8"))
    data = page.evaluate("""async () => {
      let now=0, sent=[]
      performance.now=()=>now
      window.fetch=async(url,init)=>{
        sent.push([url,Number(init.headers['X-Axiom-Remaining-Ms'])])
        now += sent.length===1 ? 47000 : 13001
        return {ok:true,json:async()=>({status:"OK",sources:["id"],answer:sent.length===1?"A":"B"})}
      }
      document.querySelector('#q').value="test"
      await document.querySelector('form').onsubmit({preventDefault(){}})
      return [sent,document.querySelector('#fast').textContent,document.querySelector('#final').textContent]
    }""")
    print(data)
    assert data[0] == [["/answer?think=0", 60000], ["/answer?think=1", 13000]]
    assert data[1:] == ["A", "—"]
    browser.close()
