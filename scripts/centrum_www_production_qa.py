"""Synthetic browser acceptance for the WWW-only Centrum redesign."""
from pathlib import Path
from functools import partial
from http.server import ThreadingHTTPServer
from threading import Thread
import argparse
from playwright.sync_api import expect, sync_playwright
from http.server import SimpleHTTPRequestHandler
ROOT=Path(__file__).resolve().parents[1]
class RequestHandler(SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
def fixture():
    # Synthetic local-only packet: existing admin role, no provider or payment requests.
    return {"auth":{"role":"admin"}, "brand":"",
            "premium_simulation":{"entitled":True,"model_ids":["research_form_v74","research_context_v75","legacy_v72"]}}
def open_frontend(context,base,data):
    page=context.new_page()
    page.set_default_timeout(4000)
    context.route("**/*",lambda route:route.continue_() if route.request.url.startswith(base) else route.abort())
    errors=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.clock.set_fixed_time("2026-11-23T15:00:00Z")
    page.goto(base+"bestbets_reference_frontend/index.html",wait_until="load")
    page.evaluate("d=>window.postMessage({type:'streamlit:render',args:{payload:d}}, '*')",data)
    expect(page.locator("#hz-admin-nav")).not_to_have_attribute("hidden","")
    return page,errors

def packet():
    data=fixture()
    day="2026-11-23"
    done={"id":"401000001","day":day,"start":day+"T01:00:00Z","away":"BOS","home":"ATL","state":"final","away_score":111,"home_score":97}
    future={"id":"401000002","day":"2026-11-24","start":"2026-11-24T01:00:00Z","away":"DET","home":"PHI","state":"scheduled"}
    teams=[{"team":t,"name":t,"wins":10,"losses":5,"sample":15,"record_verified":True} for t in ("BOS","ATL","DET","PHI")]
    players=[{"athlete_id":"123","name":"Synthetic Athlete One","team":"BOS","market":"PTS","value":35,"date":"2026-11-22","position":"F"}]
    data["home"]={"calendar_today":day,"calendar_loaded_days":[day,"2026-11-24","2026-11-25"],"calendar_games":[done,future],
      "games":[done],"ticker":[future],"source":"ESPN fixture","form":teams[:2],"form_options":teams,"form_period":"2026/27","form_available":True,
      "free_leader_day":"2026-11-22","free_leaders":[{**players[0],"detail_key":"a"*64,"opponent":"ATL"}],
      "players":players,"injury_watch":{"available":True,"rows":[
        {"name":"Synthetic Injury One","team":"BOS","badge":"OUT","status":"Out","tone":"out","note":"Fixture"},
        {"name":"Synthetic Injury Two","team":"ATL","badge":"QST","status":"Questionable","tone":"question","note":"Fixture"}]}}
    data["team_recent_results"]={"season_year":2027,"coverage":"current","stale":False,"teams":{
       t:[{"id":str(401000010+i),"start_utc":f"2026-11-{17+i:02}T01:00:00Z","points":100+i,"allowed":90,"won":True} for i in range(5)] for t in ("BOS","ATL")}}
    data["centre_watch"]={"ids":["123"],"as_of_utc":"2026-11-23T15:00:00Z","rows":{"123":{"date":"2026-11-22","pts":35,"reb":10,"ast":5,"source":"ESPN"}}}
    return data

def click_reachable(page, selector, output, label):
    """Use a normal scroll before a real click in the split desktop scroller."""
    target=page.locator(selector)
    expect(target).to_be_visible()
    target.evaluate("el=>el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})")
    expect(target).to_be_in_viewport()
    try:
        target.click()
    except Exception:
        import json
        details=target.evaluate("""el=>{
          const rect=el.getBoundingClientRect(),work=document.querySelector('#work');
          const hit=document.elementFromPoint(rect.x+rect.width/2,rect.y+rect.height/2);
          return {rect:rect.toJSON(),work:{rect:work.getBoundingClientRect().toJSON(),
            top:work.scrollTop,height:work.scrollHeight,client:work.clientHeight},
            hit:hit?.outerHTML.slice(0,400),display:getComputedStyle(el).display,
            visibility:getComputedStyle(el).visibility,animations:el.getAnimations().length,
            disabled:el.disabled,stage:getComputedStyle(document.querySelector('#stage')).transform};
        }""")
        (output/f"{label}-failure.json").write_text(json.dumps(details,indent=2))
        page.screenshot(path=output/f"{label}-failure.png",animations="disabled")
        print("CLICK_DIAGNOSTIC",label,json.dumps(details),flush=True)
        raise

def check_desktop(browser,base,output):
    for width,height in ((1231,691),(1672,941),(769,1024)):
        with browser.new_context(viewport={"width":width,"height":height},locale="pl-PL",reduced_motion="reduce") as context:
            page,errors=open_frontend(context,base,packet())
            expect(page.locator("#bc-desktop-date")).to_be_visible()
            expect(page.locator("#bestbets-centre .bc-bottom")).to_be_hidden()
            expect(page.locator("#bc-desktop-analysis")).to_contain_text("zakończone")
            expect(page.locator("#bc-desktop-analysis [data-centre-analysis]")).to_have_count(0)
            expect(page.locator("#bc-games-list .bc-winner")).to_contain_text("BOS")
            expect(page.locator("#bc-desktop-summary")).to_contain_text("Mecze dzisiaj")
            expect(page.locator(".bc-desktop-form-outcomes").first.locator("b")).to_have_count(5)
            expect(page.locator(".bc-watch-metrics").first.locator("b")).to_have_text(["35","10","5"])
            page.screenshot(path=output/f"centre-www-{width}x{height}.png",animations="disabled")
            page.locator("#bc-desktop-injury-team").select_option("BOS")
            expect(page.locator("#bc-injury-watch .bc-injury-row")).to_have_count(1)
            page.locator("#bc-desktop-injury-tone").select_option("question")
            expect(page.locator("#bc-injury-watch .bc-injury-row")).to_have_count(0)
            page.locator("#bc-desktop-injury-tone").select_option("")
            page.locator("#bc-desktop-injury-team").select_option("")
            click_reachable(page,"#bc-desktop-analysis [data-centre-next-fixture]",output,f"next-{width}x{height}")
            expect(page.locator("#bc-desktop-date")).to_have_value("2026-11-24")
            expect(page.locator("#bc-desktop-analysis [data-centre-analysis]")).to_be_visible()
            page.locator("#bc-desktop-date").fill("2026-11-25")
            expect(page.locator("#bc-desktop-analysis")).to_contain_text("Brak zaplanowanych spotkań")
            expect(page.locator("#bc-desktop-analysis [data-centre-analysis]")).to_have_count(0)
            page.locator("#bc-desktop-date").fill("2026-11-24")
            click_reachable(page,"#bc-desktop-analysis [data-centre-analysis]",output,f"analysis-{width}x{height}")
            expect(page.locator("#simulations-pane")).to_be_visible()
            expect(page.locator('#hzm-matches [data-hzm-game="401000002"]')).to_have_class(__import__("re").compile(r"\bselected\b"))
            page.locator('aside [data-page="home"]').click()
            page.locator("[data-centre-today]").click()
            page.locator("#bc-games-list [data-centre-row]").first.click()
            expect(page.locator("#hzv-game-page")).to_be_visible()
            page.locator('aside [data-page="home"]').click()
            page.evaluate("window.__centreMessages=[];window.addEventListener('message',e=>{if(e.data?.type==='streamlit:setComponentValue')window.__centreMessages.push(e.data.value)})")
            page.locator(".bc-watch-row>button[data-centre-query]").first.click()
            expect(page.locator("#query")).to_have_value(__import__("re").compile("Synthetic Athlete One"))
            assert not page.evaluate("window.__centreMessages.some(v=>v?.type==='search')")
            assert not errors,errors

def check_mobile(browser,base,output):
    with browser.new_context(viewport={"width":390,"height":844},has_touch=True,is_mobile=True,locale="pl-PL",reduced_motion="reduce") as context:
        page,errors=open_frontend(context,base,packet())
        expect(page.locator("#hz-mobile-nav")).to_be_visible()
        expect(page.locator("#bc-desktop-analysis")).to_be_hidden()
        expect(page.locator("#bc-desktop-date")).to_be_hidden()
        expect(page.locator("#bc-desktop-summary")).to_be_hidden()
        expect(page.locator(".bc-lock-preview>.bc-lock-link")).to_be_visible()
        # Legacy production home uses host/document scrolling; do not
        # import the unrelated V12.1 native scroll implementation.
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
        expect(page.locator("#hz-mobile-more-trigger")).to_be_visible()
        page.locator("#hz-mobile-more-trigger").tap()
        expect(page.locator("#hz-mobile-more-panel")).to_be_visible()
        page.screenshot(path=output/"centre-mobile-regression.png",animations="disabled")
        assert not errors,errors

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--browser",required=True,choices=["chromium","webkit"])
    p.add_argument("--channel", choices=["chrome","msedge"], help="Use an installed Chromium browser")
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=True)
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(RequestHandler,directory=ROOT))
    Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            options={"channel":args.channel} if args.browser=="chromium" and args.channel else {}
            browser=getattr(pw,args.browser).launch(**options)
            base=f"http://127.0.0.1:{server.server_port}/"
            check_desktop(browser,base,args.output)
            check_mobile(browser,base,args.output)
            browser.close()
        print(args.browser+": WWW Centrum and mobile scope checks passed")
    finally:
        server.shutdown()
