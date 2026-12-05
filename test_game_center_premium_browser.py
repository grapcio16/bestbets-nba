"""Deterministic Game Center QA; all example scores stay in this test only."""
from __future__ import annotations
import argparse
import copy
import json
from datetime import date, timedelta
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent
DOC = (ROOT / "bestbets_reference_frontend/index.html").as_uri()
PERIODS = [{"period":f"Q{i+1}","away":a,"home":h}
           for i,(a,h) in enumerate([(31,23),(26,33),(19,31),(21,24)])]
HISTORY = [
    {"id":str(401999100+i),"start":date+"T00:00:00Z","away":a,"home":h,
     "away_score":av,"home_score":hv,"state":"final"}
    for i,(date,a,h,av,hv) in enumerate([
        ("2026-10-24","ATL","CHA",128,81), ("2026-02-12","ATL","CHA",107,110),
        ("2026-02-08","CHA","ATL",126,119), ("2025-12-19","ATL","CHA",126,133),
        ("2025-11-24","CHA","ATL",110,113)])]


def verified_leader(team, *players):
    return {"status": "verified", "players": [
        {"athlete_id": athlete, "name": name, "team": team, "value": value}
        for athlete, name, value in players
    ]}


def payload(day, *, away_score=97, home_score=111, state="final", quarters=None):
    game={"id":"401999001","day":day,"start":day+"T00:00:00Z","away":"CHA","home":"ATL",
          "away_score":away_score,"home_score":home_score,"state":state}
    home={"calendar_today":day,"calendar_loaded_days":[day],"calendar_games":[game],
          "source":"SYNTHETIC LOCAL QA FIXTURE — NOT PUBLIC NBA DATA", "form_options":[
              {"team":"CHA","name":"Charlotte Hornets"},
              {"team":"ATL","name":"Atlanta Hawks"}]}
    other={"id":"401999999","start":"2026-11-10T00:00:00Z","away":"CHA","home":"ORL",
           "away_score":100,"home_score":115,"state":"final"}
    recent_cha=[other]+[
        {**other,"id":str(401999120+i),"start":f"2026-11-0{i+1}T00:00:00Z",
         "home":"MIA","away_score":120}
        for i in range(4)
    ]
    details={"id":game["id"],"day":day,"data":{
        "id":game["id"],"source":"ESPN","away":"CHA","home":"ATL",
        "leaders_by_market":{
            "away":{
                "PTS":verified_leader("CHA",("41","Test Scoring Leader A",31)),
                "REB":verified_leader("CHA",("61","Testowy Zawodnik Z Dłuższym Nazwiskiem",7),("62","Test Rebounds B",7)),
                "AST":{"status":"unavailable","players":[]},
            },
            "home":{
                "PTS":verified_leader("ATL",("70","Test Scoring Leader B",29)),
                "REB":verified_leader("ATL",("72","Test Rebounds C",10)),
                "AST":verified_leader("ATL",("80","Test Assists A",7)),
            },
        },
        "quarters":copy.deepcopy(PERIODS if quarters is None else quarters),
        "team_stats":[{"label":label,"away":away,"home":home}
            for label,away,home in [
                ("Celne z gry %","40.0%","51.0%"),("Za 3 punkty %","34.0%","37.0%"),
                ("Rzuty wolne %","84.0%","76.0%"),("Zbiórki","40","45"),
                ("Zbiórki w ataku","9","11"),("Asysty","19","28"),("Bloki","4","5"),
                ("Przechwyty","7","6"),("Straty","14","10"),("Faule","15","17"),
            ]],
        "leaders":{"away":[],"home":[{"name":"Test Scoring Leader","pts":26,"reb":6,"ast":6}]},
        "history":{"h2h":HISTORY,"recent":{"CHA":recent_cha,"ATL":[HISTORY[0]]},
                   "recent_stale":["ATL"]}}}
    return {"home":home,"schedule_game_details":details,"auth":{"role":"guest"}}


def render(page, data):
    page.evaluate("p=>window.postMessage({type:'streamlit:render',args:{payload:p}},'*')",data)
    expect(page.locator(".hzv-gc-xfactor")).to_be_visible()


def geometry(page):
    return page.evaluate("""() => {
      const overflow=[...document.querySelectorAll('.hzv-history-row,.hzv-history-date,.hzv-history-participant,.hzv-history-score,.hzv-gc-team small,.hzv-quarter-row,.hzv-quarter-total')]
        .filter(e=>e.clientWidth>0&&e.scrollWidth>e.clientWidth+1).map(e=>e.textContent);
      const boxes=[...document.querySelectorAll('.hzv-quarter-endpoint rect')].map(e=>e.getBoundingClientRect());
      const labelsOverlap=boxes.length===2 && Math.min(boxes[0].bottom,boxes[1].bottom)>
        Math.max(boxes[0].top,boxes[1].top)+.5;
      const svg=document.querySelector('.hzv-xfactor-chart svg')?.getBoundingClientRect();
      const card=document.querySelector('.hzv-gc-chart').getBoundingClientRect();
      return {viewport:innerWidth,document:document.documentElement.scrollWidth,overflow,
        labelsOverlap,chartInside:!svg||(svg.left>=card.left&&svg.right<=card.right+1&&svg.bottom<=card.bottom)};
    }""")


def verify_schedule_return(page, day):
    sample = payload(day)
    games = sample["home"]["calendar_games"]
    games[0]["start"] = day+"T20:00:00Z"
    games.extend({
        "id": str(401999200+i), "day": day, "start": day+f"T01:{i:02d}:00Z",
        "away": "CHA", "home": "BOS", "away_score": 103, "home_score": 104,
        "state": "final",
    } for i in range(18))
    sample["home"]["form_options"] = [
        {"team": name, "name": name, "wins": 10, "losses": 5, "record_verified": True}
        for name in ("CHA", "ATL", "BOS")
    ]

    def send():
        page.evaluate("p=>window.postMessage({type:'streamlit:render',args:{payload:p}},'*')", sample)

    def scroll_positions():
        return page.evaluate("""() => [
            document.getElementById('hzs-board').scrollTop,
            document.getElementById('hzv-list-view').scrollTop,
            document.getElementById('work').scrollTop,
            document.scrollingElement.scrollTop,
            document.body.scrollTop
        ]""")

    send()
    search = page.locator("#hzv-search")
    final = page.locator('#schedule-pane [data-hzs-filter="final"]')
    card = page.locator('#hzs-board [data-hzs-game="401999001"]')
    selected_date = page.locator("#hzs-date-strip [aria-pressed=true]")
    final.click()
    search.fill("CHA")
    card.scroll_into_view_if_needed()
    old_scroll = scroll_positions()
    assert max(old_scroll) > 0, old_scroll
    card.press("Enter")
    expect(page.locator("#hzv-game-back")).to_be_focused()

    # The live Streamlit frontend may remount its iframe on a server response.
    # A fresh document on the same origin must keep the public list context.
    page.reload(wait_until="load")
    send()
    expect(page.locator("#hzv-game-page")).to_be_visible()
    page.locator("#hzv-game-back").click()
    expect(page.locator("#hzv-game-page")).to_be_hidden()
    expect(search).to_have_value("CHA")
    expect(final).to_have_attribute("aria-pressed", "true")
    expect(selected_date).to_have_attribute("data-hzs-day", day)
    expect(card).to_be_focused()
    new_scroll = scroll_positions()
    assert all(abs(before-after) <= 2 for before,after in zip(old_scroll,new_scroll)), (old_scroll, new_scroll)



def verify_schedule_layout(page, day, out, w, h, mobile):
    sample = payload(day)
    home = sample["home"]
    game = home["calendar_games"][0]
    future_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()

    def fixture(suffix, away, opponent, state, status="", game_day=day):
        return {**game, "id": f"401999{suffix}", "start": game_day+"T17:00:00Z", "day": game_day,
                "away": away, "home": opponent, "state": state, "status": status}

    upcoming = fixture("002", "LAL", "HOU", "scheduled")
    following = {**upcoming, "id": "401999006", "day": future_day, "start": future_day+"T17:00:00Z"}
    matches = [
        upcoming, fixture("003", "BOS", "DAL", "live", "Q3 06:24"), game,
        fixture("004", "GSW", "OKC", "scheduled", "Postponed"),
        fixture("005", "MIN", "DEN", "scheduled", "Canceled"),
    ]
    home.update(calendar_loaded_days=[day,future_day], calendar_games=matches+[following],
                form_options=[{"team":code,"name":name,"wins":wins,"losses":losses,"record_verified":True}
                    for code,name,wins,losses in [
                        ("LAL","Los Angeles Lakers",15,5),("HOU","Houston Rockets",15,5),
                        ("SAS","San Antonio Spurs",16,4),("MIN","Minnesota Timberwolves",12,8),
                        ("DEN","Denver Nuggets",13,7),("DAL","Dallas Mavericks",9,11),
                        ("CHA","Charlotte Hornets",8,12),("ATL","Atlanta Hawks",9,11),
                        ("BOS","Boston Celtics",10,10),("DET","Detroit Pistons",12,8),
                        ("MIL","Milwaukee Bucks",13,7),
                    ]])
    sample["team_recent_results"] = {
        "coverage": "partial", "teams": {
            "SAS": [{"won": win} for win in (True, False, True, True, False)],
            "MIL": [{"won": win} for win in (False, True, True)],
        },
    }

    def send():
        page.evaluate("p=>window.postMessage({type:'streamlit:render',args:{payload:p}},'*')",sample)

    board = page.locator("#hzs-board")
    cards = board.locator(".hzs-game")
    page.locator('#schedule-pane [data-hzs-filter="all"]').click()
    page.locator("#hzv-search").fill("")
    send()
    expect(cards).to_have_count(5)
    expect(board.locator(".hzs-live .hzs-status")).to_have_text("NA ŻYWO · Q3 06:24")
    expect(board.locator(".hzs-postponed .hzs-mini-score")).to_have_text("—")
    expect(board.locator(".hzs-canceled .hzs-status")).to_have_text("ODWOŁANY")
    expect(board.locator(".hzs-final .hzv-schedule-winner")).to_have_text("111")
    expect(board.locator(".hzs-scheduled .hzs-mini-score")).not_to_contain_text("97")
    assert board.locator(".hzs-rows").evaluate("e=>getComputedStyle(e).gridTemplateColumns.split(' ').length")== (2 if mobile else 1)
    expect(page.locator("#hzv-visible-month")).to_be_visible()
    assert page.locator("#schedule-pane .hzs-team-mark img").count()==0
    if not mobile:
        expect(page.locator("#hzv-east .hzv-stand-row")).to_have_count(6)
        expect(page.locator("#hzv-west .hzv-stand-row")).to_have_count(6)
        ranks = page.locator("#hzv-west .hzv-stand-row:not(.hzv-stand-head) > :first-child")
        assert ranks.all_text_contents()==["1","2","2","4","5"]
        standings = page.locator("#hzv-west")
        expect(standings.get_by_text("L5", exact=True)).to_be_visible()
        expect(standings.get_by_role("img", name="Ostatnie mecze od najstarszego: wygrana, porażka, wygrana, wygrana, porażka")).to_have_text("WPWWP")
        expect(standings).to_contain_text("L5 niepełne")
        assert standings.evaluate("el=>el.scrollWidth<=el.clientWidth+1")
        calendar = page.locator("#hzv-calendar-toggle")
        calendar.press("Enter")
        popup = page.locator("#hzv-calendar-popup")
        expect(popup).to_be_in_viewport()
        title = popup.locator("#hzv-month-title")
        original_month = title.inner_text()
        popup.locator('[data-hzv-month="-1"]').press("Enter")
        expect(title).not_to_have_text(original_month)
        popup.locator('[data-hzv-month="1"]').press("Enter")
        expect(title).to_have_text(original_month)
        page.keyboard.press("Escape")
        expect(popup).to_be_hidden()
        expect(calendar).to_be_focused()
        west_table = page.locator('[data-hzv-table="west"]')
        west_table.click()
        expect(west_table).to_have_attribute("aria-expanded", "true")
        expect(page.locator("#hzv-west .hzv-stand-row")).to_have_count(7)
        west_table.click()
        expect(page.locator("#hzv-west .hzv-stand-row")).to_have_count(6)
    else:
        filters = page.locator(".hzv-filterbar")
        assert filters.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        expect(page.locator("#hzv-west .hzv-stand-form").first).to_be_hidden()
    page.locator("#hzv-search").scroll_into_view_if_needed()
    page.screenshot(path=str(out/f"fixture-schedule-{w}x{h}.png"),animations="disabled")
    cards.last.scroll_into_view_if_needed()
    expect(cards.last).to_be_in_viewport()
    cards.last.click()
    expect(page.get_by_role("heading",name="Mecz odwołany")).to_be_visible()
    expect(page.locator(".hzv-game-leaders")).to_have_count(0)
    page.locator("#hzv-game-back").click()
    home["calendar_games"]=[following]
    send()
    next_game=page.locator("#hzv-featured-button")
    expect(next_game).to_contain_text("NAJBLIŻSZY MECZ")
    expect(next_game).to_have_attribute("data-hzs-hero-day",future_day)
    next_game.click()
    expect(page.get_by_role("heading",name="Mecz jeszcze się nie rozpoczął")).to_be_visible()
    page.locator("#hzv-game-back").click()
    expect(page.locator("#hzs-date-strip .selected")).to_have_attribute("data-hzs-day",day)
    expect(next_game).to_be_focused()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=ROOT/"work/game-center-premium")
    parser.add_argument("--browser",choices=("chromium","webkit"),default="chromium")
    args=parser.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    report=[]
    with sync_playwright() as pw:
        browser=getattr(pw,args.browser).launch()
        for w,h in [(1920,1080),(1710,998),(1703,923),(1672,941),(1600,900),(1366,768),
                    (769,1024),(768,1024),(430,932),(390,844),(360,800),(320,720),(844,390)]:
            mobile=w<768 or (w<=1200 and h<=500)
            context=browser.new_context(viewport={"width":w,"height":h},reduced_motion="reduce",
                                        has_touch=mobile)
            page=context.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
            page.goto(DOC,wait_until="load")
            page.locator('#hz-mobile-nav [data-page="games"]' if mobile else '.nav-btn[data-page="games"]').click()
            day=page.locator(".hzs-date.selected").get_attribute("data-hzs-day")
            data=payload(day)
            results=data["schedule_game_details"]["data"]["history"]
            results["h2h"] = HISTORY + [copy.deepcopy(HISTORY[0]), {
                **HISTORY[0], "id": "401999911", "start": "2030-11-22T00:00:00Z",
            }]
            page.evaluate("p=>window.postMessage({type:'streamlit:render',args:{payload:p}},'*')",data)
            page.locator('[data-hzs-game="401999001"]').first.click()
            expect(page.locator('.hzv-gc-team.is-winner')).to_have_attribute("data-hzv-team","ATL")
            expect(page.locator('.hzv-winner-badge')).to_have_text("ZWYCIĘZCA")
            expect(page.locator('.hzv-quarter-total.is-winner')).to_have_text("111")
            quarter_rows=page.locator("[data-hzv-quarter-team]")
            expect(quarter_rows.locator(".hzv-quarter-value.is-leading")).to_have_count(4)
            expect(quarter_rows.first.locator(".hzv-quarter-value.is-leading")).to_have_text("31")
            expect(page.locator('.hzv-quarter-endpoint[data-hzv-team="ATL"]')).to_have_attribute("data-hzv-points","111")
            expect(page.locator('.hzv-quarter-endpoint[data-hzv-team="CHA"]')).to_have_attribute("data-hzv-points","97")
            expect(page.locator('.hzv-gc-callout')).to_contain_text("12 pkt (Q3)")
            leaders=page.locator(".hzv-game-leaders")
            expect(leaders.locator("[data-hzv-leader-id]")).to_have_count(6)
            away=leaders.locator('[data-hzv-leader-team="CHA"]')
            expect(away.locator('[data-hzv-leader-market="REB"] h4')).to_contain_text("ex aequo")
            assert away.locator('[data-hzv-leader-market="REB"] li strong').all_text_contents()==["7","7"]
            expect(away.locator('[data-hzv-leader-market="AST"] .hzv-leader-empty')).to_have_text("—")
            assert leaders.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
            assert away.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
            expect(page.locator(".hzv-compare-row")).to_have_count(10)
            expect(page.locator('[data-hzv-metric="Straty"]')).to_have_attribute("data-hzv-advantage","home")
            chart=page.locator(".hzv-gc-chart")
            if (w,h)==(1672,941):
                stats_box=page.locator(".hzv-gc-stats").bounding_box()
                chart_box=chart.bounding_box()
                leader_box=leaders.bounding_box()
                assert 370<=stats_box["y"]<=398 and 325<=stats_box["height"]<=360,stats_box
                assert 286<=chart_box["height"]<=320,chart_box
                assert abs(stats_box["y"]-chart_box["y"])<1,chart_box
                assert abs(stats_box["y"]-leader_box["y"])<1,leader_box
            point_button=chart.get_by_role("button",name="Punktacja")
            lead_button=chart.get_by_role("button",name="Przewaga")
            lead_button.click()
            expect(lead_button).to_be_focused()
            expect(lead_button).to_have_attribute("aria-pressed","true")
            assert chart.locator(".hzv-lead-point").evaluate_all(
                "points=>points.map(point=>Number(point.dataset.hzvLead))"
            )==[-8,-1,11,14]
            assert geometry(page)["chartInside"]
            point_button.press("Enter")
            expect(point_button).to_be_focused()
            expect(point_button).to_have_attribute("aria-pressed","true")
            history=page.locator('[data-hzv-history-panel="h2h"]')
            recent=page.locator('[data-hzv-history-panel="recent"]')
            expect(history.get_by_role("heading",name="Head to Head")).to_be_visible()
            expect(recent.get_by_role("heading",name="Ostatnie mecze",exact=True)).to_be_visible()
            expect(history.locator(".hzv-h2h-sample")).to_contain_text("n=5")
            expect(history.locator(".hzv-h2h-sample")).to_contain_text("Śr. pkt · CHA 112 · ATL 118,6")
            expect(recent.get_by_label("Porażka CHA")).to_have_text("P")
            expect(recent.get_by_label("Zwycięstwo ATL")).to_have_text("Z")
            expect(recent.locator(".hzv-history-row")).to_have_count(6)
            expect(recent.get_by_role("heading",name="CHA · ostatnie mecze 5/5")).to_be_visible()
            expect(recent.get_by_role("heading",name="ATL · ostatnie mecze 1/5 · dane opóźnione")).to_be_visible()
            rows=history.locator(".hzv-history-row")
            expect(rows).to_have_count(len(HISTORY))
            for row, fixture in zip(rows.all(),HISTORY):
                winner=fixture['away'] if fixture['away_score']>fixture['home_score'] else fixture['home']
                expect(row).to_have_attribute('data-hzv-winner',winner)
                expect(row.locator('.hzv-history-participant.is-winner')).to_have_attribute('data-hzv-team',winner)
                color="rgb(32, 233, 244)" if winner=="CHA" else "rgb(223, 131, 255)"
                assert row.locator('.hzv-score-value.is-winner').evaluate('e=>getComputedStyle(e).color')==color
            dims=geometry(page);assert not dims['overflow'],dims
            assert dims['document']<=w+1 and dims['chartInside'] and not dims['labelsOverlap'],dims
            page.locator("#hzv-game-back").scroll_into_view_if_needed()
            page.screenshot(path=str(args.out/f'fixture-home-winner-{w}x{h}.png'),animations="disabled")
            if w in (1672, 390):
                recent.scroll_into_view_if_needed()
                page.screenshot(path=str(args.out/f'fixture-history-{w}x{h}.png'),animations="disabled")
            other=recent.locator('.hzv-history-participant.is-winner[data-hzv-team="ORL"]')
            assert other.evaluate('e=>getComputedStyle(e).borderColor')=='rgb(255, 220, 134)'
            assert not geometry(page)['overflow']
            history.locator(".hzv-history-row").last.scroll_into_view_if_needed()
            expect(history.locator(".hzv-history-row").last).to_be_in_viewport()
            if (w,h)==(1672,941):
                full = payload(day)
                full_recent = full["schedule_game_details"]["data"]["history"]
                full_recent["recent"]["ATL"] = [
                    {**item, "id": str(401999810+i), "away": "ATL", "home": "BOS"}
                    for i, item in enumerate(full_recent["recent"]["CHA"])
                ]
                full_recent["recent_stale"] = []
                render(page,full)
                expect(recent.locator(".hzv-history-row")).to_have_count(10)
                expect(recent.get_by_role("heading",name="ATL · ostatnie mecze 5/5")).to_be_visible()
                recent.scroll_into_view_if_needed()
                bounds = recent.bounding_box()
                columns = recent.locator(".hzv-history-team").all()
                first_y, second_y = (column.bounding_box()["y"] for column in columns)
                assert abs(first_y-second_y)<1 and bounds["height"]<=280,bounds
                for column in columns:
                    expect(column.locator(".hzv-history-row").first).to_be_in_viewport(ratio=.995)
                    expect(column.locator(".hzv-history-row").last).to_be_in_viewport(ratio=.995)
                assert not geometry(page)["overflow"]
                page.screenshot(path=str(args.out/f'fixture-history-full-{w}x{h}.png'),animations="disabled")
            # Away winner, and close endpoint values, still use the club's cyan.
            away=payload(day,away_score=117,quarters=PERIODS[:-1]+[{"period":"Q4","away":41,"home":24}])
            render(page,away)
            expect(page.locator('.hzv-gc-team.is-winner')).to_have_attribute('data-hzv-team','CHA')
            expect(page.locator('.hzv-quarter-total.is-winner')).to_have_text('117')
            assert not geometry(page)['labelsOverlap']
            # Verified overtime totals are displayed as OT1, never as invented quarters.
            ot=payload(day,away_score=111,home_score=114,quarters=PERIODS+[{"period":"OT1","away":14,"home":3}])
            render(page,ot);expect(page.locator('.hzv-period-label').last).to_have_text('OT1')
            assert not geometry(page)['labelsOverlap']
            for broken in [[],PERIODS[:2],PERIODS[:-1]+[{"period":"Q4","away":99,"home":99}]]:
                render(page,payload(day,quarters=broken))
                expect(page.locator('.hzv-xfactor-final')).to_be_visible()
                assert page.locator('.hzv-quarter-endpoint').count()==0
                expect(lead_button).to_have_count(0)
            mismatched=payload(day)
            mismatched["schedule_game_details"]["data"]["id"]="401999009"
            render(page,mismatched)
            expect(leaders.locator("[data-hzv-leader-id]")).to_have_count(0)
            tied_quarter=PERIODS[:-1]+[{"period":"Q4","away":24,"home":24}]
            render(page,payload(day,away_score=100,quarters=tied_quarter))
            expect(quarter_rows.locator(".hzv-quarter-value.is-leading")).to_have_count(3)
            render(page,payload(day,state='live'))
            expect(leaders).to_contain_text("po potwierdzonym finale")
            expect(page.locator('.hzv-winner-badge')).to_have_count(0)
            expect(lead_button).to_have_count(0)
            expect(chart).to_contain_text("Aktualny wynik")
            expect(leaders.locator("[data-hzv-leader-id]")).to_have_count(0)
            render(page,payload(day,away_score=None,quarters=[]))
            expect(chart).to_contain_text("Brak potwierdzonego wykresu")
            expect(page.locator('.hzv-winner-badge')).to_have_count(0)
            assert 'NaN' not in page.locator('#hzv-game-content').inner_text()
            page.locator('#hzv-game-back').click();expect(page.locator('#hzv-game-page')).to_be_hidden()
            if w in (1672, 390, 844):
                verify_schedule_return(page,day)
            if w in (1672, 390):
                verify_schedule_layout(page,day,args.out,w,h,mobile)
            assert not errors,errors
            report.append({'viewport':[w,h],'winner_home_and_away':True,'club_colors':True,
                'overtime':True,'safe_fallbacks':True,'geometry':dims,'js_errors':errors})
            context.close()
        browser.close()
    (args.out/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print(f"PASS: Game Center Premium, {args.browser}, {len(report)} viewports, winners, OT, chart modes, ties, history and schedule")


if __name__=='__main__':
    main()
