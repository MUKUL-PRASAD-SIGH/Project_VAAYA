"""Capture the redesigned rehearsal in Edge, with cuts between verified UI states."""
import base64
import json
import subprocess
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

out = Path("recording/output/redesign")
out.mkdir(parents=True, exist_ok=True)
clip = out / "coast.mp4"
subprocess.run(["ffmpeg","-v","error","-y","-i","frontend/rehearsal.mp4","-t","8",
                "-metadata","title=VAAYA rehearsal "+str(time.time_ns()),"-c","copy",str(clip)],check=True)

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    page = browser.new_page(viewport=dict(width=1536,height=864), color_scheme="light")
    page.set_default_timeout(15000)
    cdp = page.context.new_cdp_session(page)
    frames = []
    def frame(event):
        frames.append((time.monotonic(),event["data"]))
        cdp.send("Page.screencastFrameAck",{"sessionId":event["sessionId"]})
    cdp.on("Page.screencastFrame",frame)
    def wait(seconds):
        page.wait_for_timeout(seconds*1000)
    def visit(route, ready):
        page.goto("http://127.0.0.1:5180"+route,wait_until="domcontentloaded")
        page.locator(ready).first.wait_for()
        page.get_by_text("Local demo",exact=False).first.wait_for()
        page.evaluate("document.fonts.ready")
        wait(.5)
    def position(selector,offset=56):
        page.locator(selector).first.evaluate("(el,y)=>window.scrollBy({top:el.getBoundingClientRect().top-y,behavior:'instant'})",offset)
        wait(.3)
    def scroll(selector,offset=60):
        page.locator(selector).first.evaluate("""(el,y)=>{
          const from=scrollY, delta=el.getBoundingClientRect().top-y;
          return new Promise(done=>{
            const start=performance.now();
            function move(t){
              const x=Math.min(1,(t-start)/1350);
              window.scrollTo({top:from+delta*x*x*(3-2*x),behavior:'instant'});
              if(x<1)requestAnimationFrame(move);else done()
            }
            requestAnimationFrame(move)
          })
        }""",offset)
    def click(loc):
        loc.evaluate("""el=>{
          const r=el.getBoundingClientRect(),ring=document.createElement('span');
          ring.style.cssText='position:fixed;pointer-events:none;z-index:9999;border:3px solid #82e7ad;background:#174c3c44;width:42px;height:42px;border-radius:50%;left:'+(r.left+r.width*.5-21)+'px;top:'+(r.top+r.height*.5-21)+'px';
          document.body.append(ring);
          ring.animate([{transform:'scale(.4)'},{transform:'scale(1.7)',opacity:0}],600).onfinish=()=>ring.remove()
        }""")
        wait(.13)
        loc.click()
    def begin(name,duration):
        global start,folder,length
        length=duration
        folder=out/name
        folder.mkdir(exist_ok=True)
        frames.clear()
        start=time.monotonic()
        cdp.send("Page.startScreencast",{"format":"jpeg","quality":92,"everyNthFrame":1})
        wait(.45)
    def end(hold=1.2):
        wait(hold)
        cdp.send("Page.stopScreencast")
        elapsed=time.monotonic()-start
        assert frames,folder
        times=[]
        for i,(t,data) in enumerate(frames):
            (folder/f"{i}.jpg").write_bytes(base64.b64decode(data))
            times.append(round(t-start,3))
        (folder/"timing.json").write_text(json.dumps([length,elapsed,times]))
        print(folder.name,length,round(elapsed,1),len(times),flush=True)
    visit("/",".destination-card")
    begin("01-home",9)
    wait(2)
    scroll("#destinations",100)
    end(2)
    for i,id in enumerate(["gulmarg","kaziranga","rann_of_kutch"]):
        visit("/destinations/"+id,".place-card")
        begin(f"0{i+2}-guide",4)
        scroll(".hub-hero",45)
        end(.8)
    visit("/",".destination-card")
    box=page.get_by_role("combobox",name="Find a destination or experience")
    position(".guide-search",222)
    begin("05-search",9)
    click(box)
    wait(.6)
    box.press_sequentially("Baga",delay=220)
    page.wait_for_selector("#row0")
    box.press("ArrowDown")
    end(1.8)
    visit("/destinations/goa",".place-card")
    begin("06-goa",8)
    wait(1)
    click(page.get_by_text("♡ Save destination",exact=True))
    end(1.6)
    begin("07-weather",8)
    scroll(".weather-panel")
    end(2.6)
    position(".areas")
    begin("08-areas",9)
    click(page.locator(".areas button").nth(1))
    wait(.8)
    click(page.locator(".directory button").first)
    wait(.9)
    click(page.locator(".atlas").get_by_text("Missions",exact=True))
    end()
    visit("/reels?destination=goa",".films video")
    movie=page.locator(".films video").first
    movie.evaluate("v=>v.play()")
    page.wait_for_function("document.querySelector('.films video').currentTime>0")
    begin("09-reels",13)
    wait(2)
    click(page.locator(".films .actions button").nth(1))
    wait(1)
    scroll(".filmbar",45)
    wait(.6)
    page.locator(".films").evaluate("el=>el.scrollBy({top:el.clientHeight,behavior:'smooth'})")
    end(2)
    visit("/destinations/goa","#community form")
    form=page.locator("#community form")
    position("#community",38)
    begin("10-report",14)
    form.locator("input[maxlength]").press_sequentially("A walk along the north coast",delay=66)
    form.locator("textarea").press_sequentially("Demo field note for a beach walk near Baga.",delay=47)
    form.locator("input[type=file]").set_input_files(clip)
    scroll("#community form",50)
    click(form.locator("input[type=checkbox]").first)
    wait(.7)
    with page.expect_response(lambda r:r.url.endswith("/reports") and r.request.method=="POST") as response:
        click(form.locator("button[type=submit]"))
    assert response.value.status==201
    form.get_by_text("waiting for review",exact=False).wait_for()
    scroll("#community form",4)
    end(1.8)
    visit("/review","input[type=password]")
    page.locator("input[type=password]").fill("practice-reviewer")
    page.get_by_text("Open queue",exact=True).click()
    approve=page.get_by_text("Approve report",exact=True)
    approve.wait_for()
    position(".review-card",85)
    begin("11-review",8)
    wait(1.2)
    scroll(".review-card",46)
    click(approve)
    approve.wait_for(state="hidden")
    end(.8)
    visit("/destinations/goa",".report-card")
    position(".report-card",68)
    begin("12-feed",6)
    page.locator(".report-card video").first.evaluate("v=>v.play()")
    end(3)
    visit("/missions?destination=goa",".mission-card")
    begin("13-join",12)
    click(page.get_by_role("button",name="Recruiting",exact=True))
    scroll(".mission-card",52)
    click(page.locator(".mission-join input").first)
    wait(.7)
    click(page.get_by_text("Join mission",exact=True).first)
    page.get_by_text("Open participant workspace").first.wait_for()
    end(2)
    visit("/steward","input[type=password]")
    page.locator("input[type=password]").fill("practice-steward")
    page.get_by_text("Open workspace",exact=True).click()
    records=page.get_by_text("View private activity records").first
    records.wait_for()
    position(".mission-steward-card:last-child",50)
    begin("14-proof",12)
    click(records)
    page.wait_for_selector(".mission-operations")
    scroll(".mission-operations",86)
    end(2.4)
    begin("15-batch",10)
    scroll(".mission-batch-list",65)
    end(2.5)
    visit("/rewards",".wallet-balance")
    begin("16-wallet",10)
    wait(1.5)
    scroll(".wallet-badges",98)
    end(1.8)
    visit("/destinations/goa",".impact-metrics")
    position("#impact",88)
    begin("17-impact",8)
    scroll("#impact",48)
    end(2.3)
    visit("/trips?destination=goa",".trip-place-card")
    page.locator(".trip-controls select").first.select_option("goa")
    wait(.5)
    position(".trip-place-grid",110)
    begin("18-stops",6)
    for i in range(2):
        click(page.get_by_text("Add stop",exact=True).first)
        wait(.65)
    end(.5)
    position(".trip-impact-launch",300)
    begin("19-change",11)
    page.locator(".trip-impact-launch select").select_option(index=1)
    wait(.7)
    click(page.get_by_text("Simulate source change",exact=True))
    scroll(".trip-impact-result",136)
    wait(1.6)
    click(page.get_by_text("Use this alternative",exact=True))
    page.get_by_text("Added to itinerary").wait_for()
    end()
    visit("/",".destination-card")
    position("#destinations",60)
    begin("20-close",8)
    scroll("main",35)
    end(2)
    browser.close()
