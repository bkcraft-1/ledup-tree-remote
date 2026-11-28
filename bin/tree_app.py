#!/usr/bin/env python3
"""The Christmas Tree app: a small standalone web app for a LEDUP tree (standard library only): own origin, manifest, icon and service worker, so it installs as a home-screen app.

    tree_app.py [--port 8772] [--host 127.0.0.1]     serve the app (loopback by default)
    tree_app.py --check                              print the state the page would show, and exit

The app has no login. By default it listens on 127.0.0.1 only, so only this machine can reach it. Whether to expose it beyond that
(an ssh tunnel, a reverse proxy with authentication, a private VPN) is your choice; see the README. Do not bind it to a public address.

One dark screen (plus /lab: every command number 00-FF to try, with notes in state/lab-notes.json, a phone/published style switch and "Listen 60 s" for the stock app's presses): Power (a toggle: the tree reports nothing back, so the state shown is a guess, with a control to fix it), one button per command in
settings/tree.json (new codes appear without code changes; they sit in the groups named there: modes, color modes, extras), the last command sent, and a daily ON/OFF
schedule that tree_schedule.py (run every minute by cron or a systemd timer) reads from state/schedule.json. Every send is tree.py, one at a time.
Python 3.9, standard library only.
"""
import argparse
import datetime
import json
import os
import sys
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tree_core  # noqa: E402
import tree_icon  # noqa: E402
import tree_lab  # noqa: E402

MODULE = os.path.dirname(HERE)
DEFAULT_PORT = 8772
MAX_BODY = 4096
_SENDING = threading.Lock()      # tree.py also locks across processes (the scheduled runner); this one makes a second tap wait its turn politely
_NOTES = threading.Lock()

MANIFEST = {"name": "Christmas Tree", "short_name": "Tree", "start_url": "/", "scope": "/", "display": "standalone",
            "background_color": "#08100c", "theme_color": "#08100c",
            "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
                      {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png"},
                      {"src": "/icon.svg", "sizes": "any", "type": "image/svg+xml"}]}

SW = """const SHELL='tree-v1';
self.addEventListener('install',e=>{e.waitUntil(caches.open(SHELL).then(c=>c.addAll(['/','/icon.svg','/manifest.webmanifest'])).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(self.clients.claim())});
self.addEventListener('fetch',e=>{
  const r=e.request; if(r.method!=='GET'||new URL(r.url).pathname.startsWith('/api/')) return;
  e.respondWith(fetch(r).then(res=>{const copy=res.clone(); caches.open(SHELL).then(c=>c.put(r,copy)); return res}).catch(()=>caches.match(r)));
});"""


def _head(title, app_title, manifest):
    """The one <head> both pages share (the Lab differs only in its title, home-screen name and manifest)."""
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>\n"
            '<meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover">\n'
            "<meta name=color-scheme content=dark>\n"
            "<meta name=apple-mobile-web-app-capable content=yes><meta name=mobile-web-app-capable content=yes>\n"
            '<meta name=apple-mobile-web-app-title content="' + app_title + '"><meta name=apple-mobile-web-app-status-bar-style content=black-translucent>\n'
            '<meta name=theme-color content="#08100c">\n'
            "<link rel=manifest href=" + manifest + "><link rel=icon href=/icon.svg type=image/svg+xml><link rel=apple-touch-icon href=/apple-touch-icon.png>\n"
            "<title>" + title + "</title>\n")


# Shared look: deep evergreen-black, warm-white amber as the accent, the four classic bulb colors kept for "multicolor" only.
BASE_CSS = r"""
:root{--bg:#08100c;--s0:#0b140f;--s1:#101a15;--s2:#15211b;--s3:#1c2b23;--line:rgba(220,240,228,.08);--line2:rgba(220,240,228,.15);
 --ink:#f4efe6;--mute:#a7b4ab;--quiet:#8a9a90;--amber:#ffc477;--amber2:#ffdcac;--amberd:#e09a45;
 --r:#ff5f55;--g:#3fd27f;--b:#5a95ff;--y:#ffc93f;--bad:#ff9a8c;
 --hf:ui-rounded,"SF Pro Rounded",-apple-system,BlinkMacSystemFont,system-ui,sans-serif;
 --tf:-apple-system,BlinkMacSystemFont,"SF Pro Text",system-ui,"Segoe UI",Roboto,sans-serif;
 --mf:ui-monospace,"SF Mono",SFMono-Regular,Menlo,monospace}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;background:var(--bg)}
body{margin:0;color:var(--ink);font:16px/1.45 var(--tf);-webkit-font-smoothing:antialiased;min-height:100vh}
button,select,input,textarea{font:inherit;color:inherit}
button{-webkit-tap-highlight-color:transparent;cursor:pointer;background:none;border:0;padding:0;margin:0}
button:disabled{cursor:default}
a{-webkit-tap-highlight-color:transparent}
:focus{outline:none}:focus-visible{outline:2px solid var(--amber);outline-offset:2px}
svg{display:block}
.ico{fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
.killed{display:flex;gap:10px;align-items:flex-start;background:#2a1411;box-shadow:inset 0 0 0 1px rgba(255,154,140,.45);color:#ffd2cb;border-radius:16px;padding:12px 14px;margin:6px 0 14px;font-size:15px;line-height:1.35}
.killed::before{content:"";flex:none;width:8px;height:8px;margin-top:6px;border-radius:50%;background:var(--bad);box-shadow:0 0 8px var(--bad)}
.killed[hidden]{display:none}
"""

MAIN_CSS = r"""
body{padding:max(50px,calc(env(safe-area-inset-top) + 12px)) 0 calc(84px + env(safe-area-inset-bottom))}
body::before{content:"";position:fixed;left:0;right:0;top:0;height:75vh;pointer-events:none;z-index:-1;
 background:radial-gradient(70% 45% at 50% 22%,rgba(255,178,92,.13),transparent 70%);opacity:.25;transition:opacity .8s}
body.lit::before{opacity:1}
main{max-width:540px;margin:0 auto;padding:0 20px}
.top{display:flex;align-items:center;justify-content:center;gap:10px;margin:0}
.top h1{font:600 17px/1.2 var(--hf);letter-spacing:.3px;margin:0;color:var(--mute)}
.mark{display:flex;gap:4px}.mark i{width:6px;height:6px;border-radius:50%}
.mark i:nth-child(1){background:var(--r)}.mark i:nth-child(2){background:var(--g)}.mark i:nth-child(3){background:var(--b)}.mark i:nth-child(4){background:var(--y)}
.hero{display:flex;flex-direction:column;align-items:center;padding:6px 0 0;text-align:center}
.ring{position:relative;width:206px;height:206px;display:grid;place-items:center}
.halo{position:absolute;inset:0;pointer-events:none}
.halo i{position:absolute;left:50%;top:50%;width:8px;height:8px;margin:-4px;border-radius:50%;background:#223029;
 transform:rotate(calc(var(--i) * 22.5deg)) translateY(-94px);transition:background .6s,box-shadow .6s}
.hero[data-p=unknown] .halo i{background:#3a3325}
.lit .halo i{background:var(--c,var(--amber));box-shadow:0 0 9px 1px var(--c,var(--amber))}
.pwr{position:relative;width:132px;height:132px;border-radius:50%;display:grid;place-items:center;color:var(--quiet);
 background:radial-gradient(circle at 50% 32%,#1d2a23,#101914 72%);
 box-shadow:inset 0 1px 0 rgba(255,255,255,.07),0 0 0 1px var(--line2),0 14px 34px rgba(0,0,0,.55);transition:box-shadow .5s,background .5s,color .5s,transform .12s}
.pwr svg{width:44px;height:44px;stroke-width:2.3}
.lit .pwr{color:var(--amber2);background:radial-gradient(circle at 50% 36%,#4b3519,#2a1f12 56%,#18130d);
 box-shadow:inset 0 1px 0 rgba(255,220,170,.2),0 0 0 1px rgba(255,196,119,.55),0 0 44px rgba(255,170,80,.30),0 0 110px rgba(255,170,80,.14)}
.lit .pwr svg{filter:drop-shadow(0 0 6px rgba(255,196,119,.75))}
.pwr:active{transform:scale(.97)}
.sending .halo i{background:var(--amber);box-shadow:0 0 9px 1px var(--amber);animation:chase 1.1s linear infinite;animation-delay:calc(var(--i) * .06875s - 1.1s)}
@keyframes chase{0%{opacity:1}40%,100%{opacity:.12}}
.state{font:600 27px/1.15 var(--hf);margin:10px 0 2px;letter-spacing:.2px;min-height:31px}
.sub{margin:0;color:var(--mute);font-size:15px}
.fix{display:flex;gap:8px;align-items:center;justify-content:center;margin-top:8px;min-height:44px;color:var(--quiet);font-size:14px}
.ghost{position:relative;min-height:34px;padding:0 14px;border-radius:17px;box-shadow:inset 0 0 0 1px var(--line2);color:var(--ink);font-size:14px}
.ghost::after{content:"";position:absolute;inset:-5px -2px}
.ghost:disabled{opacity:.4}
.gh{font:600 12.5px/1 var(--hf);text-transform:uppercase;letter-spacing:1.6px;color:var(--mute);margin:30px 4px 12px}
.tiles{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.tile{position:relative;display:flex;flex-direction:column;align-items:stretch;justify-content:space-between;gap:12px;min-height:100px;padding:14px 14px 13px;border-radius:20px;text-align:left;overflow:hidden;
 background:linear-gradient(180deg,var(--s2),var(--s1));box-shadow:inset 0 0 0 1px var(--line);transition:box-shadow .3s,opacity .3s,transform .12s,background .3s}
.tile.wide{grid-column:span 2}
.tile:active{transform:scale(.98)}
.tile .lbl{font-weight:600;font-size:15.5px;line-height:1.25}
.tile .tx{display:flex;flex-direction:column;gap:3px}
.tile .meta{display:flex;gap:8px;align-items:center}
.tile .hint{font-size:13px;color:var(--mute)}
.tag{font-size:12px;font-weight:600;letter-spacing:.2px;color:var(--amber)}
.tag:empty{display:none}
.unc{font-size:11.5px;color:var(--amber);box-shadow:inset 0 0 0 1px rgba(255,196,119,.5);border-radius:9px;padding:1px 7px}
.tile.on{background:linear-gradient(180deg,#262116,#18170f);box-shadow:inset 0 0 0 1.5px rgba(255,196,119,.72),0 0 28px rgba(255,170,80,.10)}
.tile .bar{position:absolute;left:0;right:0;bottom:0;height:3px;background:linear-gradient(90deg,var(--amberd),var(--amber2));transform-origin:left;transform:scaleX(0);opacity:0}
.busy.tile .bar,.busy.item .bar{opacity:1;animation:prog 3.4s cubic-bezier(.25,.6,.35,1) forwards}
@keyframes prog{to{transform:scaleX(.97)}}
.act:disabled:not(.busy){opacity:.38}
/* the bulb previews: a short string of lights per mode */
.fx{position:relative;display:block;height:24px}
.fx svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
.fx path{fill:none;stroke:#2f4137;stroke-width:1.3}
.fx .bulbs{position:absolute;inset:0;display:flex;justify-content:space-between;padding:0 3px}
.fx i{position:relative;flex:none;width:10px;height:10px;border-radius:50%;background:var(--c);box-shadow:0 0 8px var(--c)}
.warm i{--c:var(--amber)}
.multi i:nth-child(4n+1){--c:var(--r)}.multi i:nth-child(4n+2){--c:var(--g)}.multi i:nth-child(4n+3){--c:var(--b)}.multi i:nth-child(4n){--c:var(--y)}
.twinkle i{animation:tw 2.6s ease-in-out infinite}
.twinkle i:nth-child(2n){animation-duration:3.3s;animation-delay:-1.4s}
.twinkle i:nth-child(3n){animation-duration:2.1s;animation-delay:-.5s}
.twinkle i:nth-child(5n+1){animation-duration:3.9s;animation-delay:-2.6s}
.twinkle i:nth-child(7n+4){animation-duration:1.7s;animation-delay:-1.1s}
@keyframes tw{0%,55%,100%{opacity:1}72%{opacity:.15}}
.breathe .bulbs{animation:br 4.6s ease-in-out infinite}
@keyframes br{0%,100%{opacity:1}50%{opacity:.08}}
.roll i{animation:br 5.2s ease-in-out infinite;animation-delay:calc(var(--k) * -.65s)}
.drift i{--c:#ff5f55;animation:cv 12s linear infinite;animation-delay:calc(var(--k) * -.9s)}
@keyframes cv{0%,100%{background:#ff5f55;box-shadow:0 0 8px #ff5f55}25%{background:#ffc93f;box-shadow:0 0 8px #ffc93f}50%{background:#3fd27f;box-shadow:0 0 8px #3fd27f}75%{background:#5a95ff;box-shadow:0 0 8px #5a95ff}}
.flip i{background:none;box-shadow:none}
.flip i::before,.flip i::after{content:"";position:absolute;inset:0;border-radius:50%}
.flip i::before{background:var(--amber);box-shadow:0 0 8px var(--amber);animation:flA 1s steps(1,end) infinite}
.flip i::after{background:var(--c2);box-shadow:0 0 8px var(--c2);opacity:0;animation:flB 1s steps(1,end) infinite}
.flip i:nth-child(4n+1){--c2:var(--r)}.flip i:nth-child(4n+2){--c2:var(--g)}.flip i:nth-child(4n+3){--c2:var(--b)}.flip i:nth-child(4n){--c2:var(--y)}
.flip.slow i::before{animation:flA2 3.6s ease-in-out infinite}.flip.slow i::after{animation:flB2 3.6s ease-in-out infinite}
@keyframes flA{0%{opacity:1}50%{opacity:0}}
@keyframes flB{0%{opacity:0}50%{opacity:1}}
@keyframes flA2{0%,40%{opacity:1}50%,90%{opacity:0}100%{opacity:1}}
@keyframes flB2{0%,40%{opacity:0}50%,90%{opacity:1}100%{opacity:0}}
/* More and Schedule: quiet cards that open */
.card{margin-top:14px;border-radius:20px;background:var(--s1);box-shadow:inset 0 0 0 1px var(--line)}
.card.more{margin-top:30px}
summary{list-style:none;cursor:pointer;-webkit-tap-highlight-color:transparent}
summary::-webkit-details-marker{display:none}
.sumrow{display:flex;align-items:center;gap:14px;min-height:64px;padding:10px 16px}
.ic{width:36px;height:36px;border-radius:50%;display:grid;place-items:center;background:var(--s3);color:var(--amber);flex:none}
.ic svg{width:19px;height:19px}
.sx{flex:1;min-width:0}
.sx b{display:block;font-weight:600;font-size:16px}
.sx small{display:block;color:var(--mute);font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chev{width:18px;height:18px;color:var(--quiet);transition:transform .2s;flex:none}
details[open]>summary .chev{transform:rotate(90deg)}
.irow{display:flex;align-items:stretch;border-top:1px solid var(--line)}
.item{position:relative;flex:1;min-width:0;display:flex;align-items:center;gap:14px;min-height:62px;padding:10px 4px 10px 16px;text-align:left;overflow:hidden}
.item .ic{background:var(--s2);color:var(--mute)}
.item.on .ic{color:var(--amber);box-shadow:inset 0 0 0 1px rgba(255,196,119,.6)}
.item .bar{position:absolute;left:0;right:0;bottom:0;height:2px;background:var(--amber);transform-origin:left;transform:scaleX(0);opacity:0}
.item .tag{flex:none;margin-right:4px}
.info{width:52px;flex:none;display:grid;place-items:center;color:var(--quiet)}
.info svg{width:21px;height:21px}
.irow.open .info{color:var(--amber)}
.irow.open .sx small{white-space:normal}
.mtext{margin:-8px 0 0;padding:0 18px 14px 66px;color:var(--mute);font-size:14px;line-height:1.4}
.sbody{padding:0 16px 16px}
.row{display:flex;align-items:center;justify-content:space-between;gap:12px;min-height:58px;border-top:1px solid var(--line);font-size:15.5px}
.row.col{flex-direction:column;align-items:stretch;justify-content:center;gap:8px;padding:12px 0 14px}
.row.col>span{font-size:13.5px;color:var(--mute)}
.tv{display:flex;align-items:center;gap:4px}
input[type=time],select{appearance:none;-webkit-appearance:none;background:var(--s0);border:1px solid var(--line2);border-radius:12px;padding:0 12px;min-height:44px;font-size:17px;color:var(--ink)}
input[type=time]{min-width:122px;text-align:center}
select{width:100%;padding-right:36px;font-size:16px;background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%238a9a90' stroke-width='2' stroke-linecap='round'%3E%3Cpath d='M7 10l5 5 5-5'/%3E%3C/svg%3E");background-repeat:no-repeat;background-position:right 10px center;background-size:18px}
.clear{min-height:44px;padding:0 8px;color:var(--quiet);font-size:14px}
.sw{position:relative;width:52px;height:32px;flex:none}.sw input{opacity:0;position:absolute;inset:0;width:100%;height:100%;margin:0;cursor:pointer}
.sw span{position:absolute;inset:0;border-radius:16px;background:#2a3832;transition:.2s;pointer-events:none}
.sw span::after{content:"";position:absolute;left:3px;top:3px;width:26px;height:26px;border-radius:50%;background:#e9ece8;transition:.2s;box-shadow:0 1px 3px rgba(0,0,0,.4)}
.sw input:checked+span{background:var(--amberd)}.sw input:checked+span::after{left:23px}
.sw input:focus-visible+span{outline:2px solid var(--amber);outline-offset:2px}
.save{display:block;width:100%;margin-top:6px;min-height:52px;border-radius:16px;background:rgba(255,196,119,.12);box-shadow:inset 0 0 0 1px rgba(255,196,119,.5);color:var(--amber2);font-weight:600;font-size:16px}
.note{color:var(--quiet);font-size:13px;margin:12px 2px 0;line-height:1.4}
.sched.run .ic{box-shadow:inset 0 0 0 1px rgba(255,196,119,.6)}
/* the dock: last command, feedback, the Lab link; it has its own strip, so it never covers a control */
.dock{position:fixed;left:0;right:0;bottom:0;z-index:20;padding:0 16px env(safe-area-inset-bottom);background:rgba(8,16,12,.88);
 -webkit-backdrop-filter:blur(18px) saturate(1.3);backdrop-filter:blur(18px) saturate(1.3);box-shadow:0 -1px 0 var(--line)}
.dock .in{max-width:540px;margin:0 auto;display:flex;align-items:center;gap:10px;min-height:56px;padding:6px 4px}
.di{flex:none;width:18px;height:18px;display:grid;place-items:center;color:var(--amber)}
.di svg{width:18px;height:18px}
.dock[data-k=idle] .di::before{content:"";width:8px;height:8px;border-radius:50%;background:#4a5a51}
.lit .dock[data-k=idle] .di::before{background:var(--amber);box-shadow:0 0 8px var(--amber)}
.dock[data-k=busy] .di::before{content:"";width:14px;height:14px;border-radius:50%;border:2px solid rgba(255,196,119,.25);border-top-color:var(--amber);animation:spin .8s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
.dt{flex:1;min-width:0;font-size:14.5px;color:var(--mute)}
#dk_t{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
#dk_t b{color:var(--ink);font-weight:600}
#dk_t .k{font:600 11px/1 var(--hf);text-transform:uppercase;letter-spacing:1.2px;color:var(--quiet);margin-right:8px}
#dk_d{display:block;font-size:12.5px;color:var(--quiet);overflow:hidden;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;word-break:break-word}
#dk_d[hidden]{display:none}
.dock[data-k=ok] #dk_t{color:var(--ink)}
.dock[data-k=err]{background:rgba(44,18,15,.94);box-shadow:0 -1px 0 rgba(255,154,140,.35)}
.dock[data-k=err] .di{color:var(--bad)}
.dock[data-k=err] #dk_t{color:#ffd2cb;white-space:normal;font-weight:600}
.lab{flex:none;min-width:48px;min-height:44px;display:flex;align-items:center;justify-content:flex-end;color:var(--quiet);font-size:14.5px;text-decoration:none;padding:0 2px 0 10px}
@media (prefers-reduced-motion:reduce){
 .fx *,.fx *::before,.fx *::after,.fx .bulbs,.sending .halo i,.dock[data-k=busy] .di::before{animation:none!important}
 .twinkle i:nth-child(3n+2){opacity:.28}.twinkle i:nth-child(4n+1){opacity:.6}
 .breathe i{opacity:calc(1 - var(--t) * .85)}
 .roll i:nth-child(2n){opacity:.3}
 .drift i{--c:hsl(calc(var(--k) * 42deg) 90% 62%);background:var(--c);box-shadow:0 0 8px var(--c)}
 .flip i::after{opacity:0}.flip:not(.slow) i:nth-child(2n)::after,.flip.slow i:nth-child(n+4)::after{opacity:1}
 .flip:not(.slow) i:nth-child(2n)::before,.flip.slow i:nth-child(n+4)::before{opacity:0}
 .busy.tile .bar,.busy.item .bar{animation:none;transform:scaleX(.6)}
 .sending .halo i:nth-child(2n){opacity:.3}
 *{transition:none!important}
}
@media (min-width:700px){main{padding-top:10px}.tiles{gap:14px}}
"""

POWER_SVG = '<svg class=ico viewBox="0 0 24 24" aria-hidden=true><path d="M12 3.6v7.6"/><path d="M7.1 6.7a7.4 7.4 0 1 0 9.8 0"/></svg>'
CHEV_SVG = '<svg class="ico chev" viewBox="0 0 24 24" aria-hidden=true><path d="M9.5 6l6 6-6 6"/></svg>'
CLOCK_SVG = '<svg class=ico viewBox="0 0 24 24" aria-hidden=true><circle cx="12" cy="12" r="8.4"/><path d="M12 7.4V12l3.1 2"/></svg>'
HALO = "".join('<i style="--i:%d"></i>' % i for i in range(16))

MAIN_BODY = r"""<body><main>
<header class=top><span class=mark aria-hidden=true><i></i><i></i><i></i><i></i></span><h1>Christmas Tree</h1></header>
<div id=killed class=killed hidden role=alert><div><b>The kill switch is on.</b> Nothing will be sent until it is removed.</div></div>
<section class=hero id=hero data-p=unknown>
 <div class=ring><div class=halo id=halo aria-hidden=true>@HALO@</div>
  <button id=power class="pwr act" aria-label="Power toggle">@POWER@</button></div>
 <p class=state id=ptext></p>
 <p class=sub id=pguess>The tree never answers, so this is a guess.</p>
 <div class=fix id=fix></div>
</section>
<div id=groups></div>
<details class="card sched" id=sched>
 <summary class=sumrow><span class=ic>@CLOCK@</span><span class=sx><b>Schedule</b><small id=s_sum>No schedule</small></span>@CHEV@</summary>
 <div class=sbody>
  <label class=row><span>Run the schedule</span><span class=sw><input type=checkbox id=s_enabled><span></span></span></label>
  <div class=row><span>Turn on at</span><span class=tv><input type=time id=s_on aria-label="Turn on at"><button class=clear data-clear=s_on aria-label="Clear the on time">Clear</button></span></div>
  <div class=row><span>Turn off at</span><span class=tv><input type=time id=s_off aria-label="Turn off at"><button class=clear data-clear=s_off aria-label="Clear the off time">Clear</button></span></div>
  <label class="row col"><span>On with mode</span><select id=s_mode></select></label>
  <label class="row col"><span>When turning on</span><select id=s_beh></select></label>
  <button class="save act" id=save>Save schedule</button>
  <p class=note>Times are this machine's clock. Power is a toggle and the tree never answers, so a scheduled on only sends power when the tree is probably off.</p>
 </div>
</details>
</main>
<div class=dock id=dock data-k=idle role=status aria-live=polite><div class=in><span class=di id=dk_i aria-hidden=true></span><span class=dt><span id=dk_t>Loading…</span><small id=dk_d hidden></small></span><a class=lab href=/lab>Lab</a></div></div>
<script>
const $=id=>document.getElementById(id);let V=null,busy=false,syncSched=true,sig='',dockT=null;
const I=d=>'<svg class=ico viewBox="0 0 24 24" aria-hidden=true>'+d+'</svg>';
const SVG={cycle:I('<path d="M19.5 10.5A7.6 7.6 0 0 0 6 6.8L4.5 8.3"/><path d="M4.5 4.5v3.8h3.8"/><path d="M4.5 13.5A7.6 7.6 0 0 0 18 17.2l1.5-1.5"/><path d="M19.5 19.5v-3.8h-3.8"/>'),
 dim:I('<circle cx="12" cy="12" r="3.8"/><path d="M12 3.5v1.8M12 18.7v1.8M3.5 12h1.8M18.7 12h1.8M6 6l1.3 1.3M16.7 16.7L18 18M6 18l1.3-1.3M16.7 7.3L18 6"/>'),
 clock:I('<circle cx="12" cy="12" r="8.4"/><path d="M12 7.4V12l3.1 2"/>'),dot:I('<circle cx="12" cy="12" r="3.4"/>'),
 more:I('<circle cx="6" cy="12" r="1.2"/><circle cx="12" cy="12" r="1.2"/><circle cx="18" cy="12" r="1.2"/>'),
 info:I('<circle cx="12" cy="12" r="8.6"/><path d="M12 11v5.2"/><path d="M12 7.7v.1"/>'),
 check:I('<path d="M5 12.5l4.2 4.2L19 7"/>'),alert:I('<circle cx="12" cy="12" r="8.6"/><path d="M12 7.6v5.2"/><path d="M12 16.3v.1"/>'),
 chev:I('<path d="M9.5 6l6 6-6 6"/>').replace('class=ico','class="ico chev"')};
const FX={'steady-ww':'warm','steady-mlt':'multi','twinkle-ww':'warm twinkle','slow-fade-ww':'warm breathe','slow-fade-mlt':'multi breathe',
 'slow-color-variable':'drift','fast-flip':'flip','slow-flip':'flip slow','slow-fade-colors':'multi roll'};
const ICON={'demo-cycle':'cycle','demo':'cycle','dimmer':'dim','timer':'clock'};
function fxFor(b){if(FX[b.code])return FX[b.code];const l=(b.label||'').toLowerCase(),pal=/multi|colou?r/.test(l)?'multi':'warm';
 if(/twinkle/.test(l))return pal+' twinkle';if(/flip/.test(l))return /slow/.test(l)?'flip slow':'flip';if(/fade|breath/.test(l))return pal+' breathe';
 if(/variable|rainbow|cycle/.test(l))return 'drift';return pal}
function ago(iso){const s=Math.max(0,(Date.now()-new Date(iso).getTime())/1000);if(s<60)return 'just now';if(s<3600)return Math.round(s/60)+' min ago';
 const d=new Date(iso);return d.toLocaleString([], {weekday:'short',hour:'numeric',minute:'2-digit'})}
function name(code){if(code==='power')return 'Power toggle';const b=(V&&V.buttons||[]).find(x=>x.code===code);return b?b.label:code}
function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e}
function strip(cls,n){const s=el('span','fx '+cls);s.setAttribute('aria-hidden','true');
 s.innerHTML='<svg viewBox="0 0 100 24" preserveAspectRatio="none"><path d="M0 2Q50 24 100 2" vector-effect="non-scaling-stroke"/></svg>';
 const w=el('span','bulbs');for(let k=0;k<n;k++){const t=.05+.9*k/(n-1),y=2+44*t*(1-t);const i=el('i');i.style.cssText='--k:'+k+';--t:'+(k/(n-1)).toFixed(3)+';margin-top:'+(y-2).toFixed(1)+'px';w.append(i)}
 s.append(w);return s}
function split(h){h=(h||'').trim();if(!h)return ['',''];const m=h.match(/^(.+?[.;])\s+(.*)$/);let a=m?m[1]:h,b=m?m[2]:'';a=a.replace(/;$/,'.');return [a.charAt(0).toUpperCase()+a.slice(1),b]}
function tile(b,wide){const e=el('button','tile act'+(wide?' wide':''));e.dataset.code=b.code;const tx=el('span','tx');tx.append(el('span','lbl',b.label));
 if(b.hint)tx.append(el('span','hint',b.hint));
 const m=el('span','meta');if(b.unconfirmed)m.append(el('span','unc','unconfirmed'));m.append(el('span','tag'));tx.append(m);e.append(strip(fxFor(b),wide?12:6),tx,el('span','bar'));
 e.onclick=()=>post({action:'mode',name:b.code},e,b.label);return e}
function moreList(bs){const d=el('details','card more');const s=el('summary','sumrow');s.innerHTML='<span class=ic>'+SVG.more+'</span><span class=sx><b>More</b><small></small></span>'+SVG.chev;
 s.querySelector('small').textContent=bs.map(b=>b.label).join(', ');d.append(s);
 for(const b of bs){const row=el('div','irow'),e=el('button','item act');e.dataset.code=b.code;const [short,rest]=split(b.hint);
  e.innerHTML='<span class=ic>'+(SVG[ICON[b.code]]||SVG.dot)+'</span><span class=sx><b></b><small></small></span>';
  e.querySelector('b').textContent=b.label;e.querySelector('small').textContent=short||(b.unconfirmed?'Unconfirmed':'');
  if(b.unconfirmed)e.append(el('span','unc','unconfirmed'));e.append(el('span','tag'),el('span','bar'));
  e.onclick=()=>post({action:'mode',name:b.code},e,b.label);row.append(e);d.append(row);
  if(rest||short.length>38){const i=el('button','info');i.setAttribute('aria-label','About '+b.label);i.setAttribute('aria-expanded','false');i.innerHTML=SVG.info;
   const p=el('p','mtext',rest);p.hidden=true;i.onclick=()=>{const o=!row.classList.contains('open');row.classList.toggle('open',o);p.hidden=!o||!rest;i.setAttribute('aria-expanded',String(o))};row.append(i);d.append(p)}}
 return d}
function section(label,bs){if(!bs.length)return;const d=el('div','tiles');bs.forEach((b,i)=>d.append(tile(b,bs.length%2===1&&i===0)));$('groups').append(el('h2','gh',label),d)}
function build(){$('groups').textContent='';
 const lamp=V.buttons.filter(b=>b.group==='main'||b.group==='color');      // the stock modes, shown by what the lights look like
 section('White',lamp.filter(b=>/^warm/.test(fxFor(b))));section('Color',lamp.filter(b=>!/^warm/.test(fxFor(b))));
 for(const g of V.groups){if(g.code==='main'||g.code==='color'||g.code==='extras')continue;section(g.label,V.buttons.filter(b=>b.group===g.code))}
 const more=V.buttons.filter(b=>b.group==='extras');if(more.length)$('groups').append(moreList(more))}
function t12(v){if(!v)return '';const p=v.split(':'),h=+p[0];return (h%12||12)+':'+p[1]+(h<12?' AM':' PM')}
function schedLine(s){const p=[];if(s.on)p.push('on '+t12(s.on));if(s.off)p.push('off '+t12(s.off));if(!p.length)return 'No schedule';
 const t=p.join(', ');return s.enabled?t.charAt(0).toUpperCase()+t.slice(1):'Paused · '+t}
function dock(k,t,d){const e=$('dock');e.dataset.k=k;$('dk_t').textContent=t;const dd=$('dk_d');dd.textContent=d||'';dd.hidden=!d;
 $('dk_i').innerHTML=k==='ok'?SVG.check:k==='err'?SVG.alert:'';clearTimeout(dockT);if(k==='ok')dockT=setTimeout(idle,4000)}
function idle(){clearTimeout(dockT);$('dock').dataset.k='idle';$('dk_i').innerHTML='';$('dk_d').hidden=true;const t=$('dk_t');t.textContent='';
 if(V&&V.last){t.append(el('span','k','Last'),el('b','',name(V.last.code)),' · '+ago(V.last.at))}else t.textContent=V?'Nothing sent yet':'Loading…'}
function update(){
 const p=V.power,on=p==='on';document.body.classList.toggle('lit',on);$('hero').dataset.p=p;
 $('ptext').textContent=on?'Probably on':p==='off'?'Probably off':'On or off?';
 $('pguess').textContent=on?'Tap to switch it off':p==='off'?'Tap to switch it on':'Tap to toggle the power';
 $('power').setAttribute('aria-label','Power toggle. '+$('ptext').textContent+'. The tree never answers, so this is a guess.');
 const fx=$('fix');fx.textContent='';const mk=(t,v)=>{const b=el('button','ghost act',t);b.disabled=busy;b.onclick=()=>post({action:'set-state',value:v},b);return b};
 if(p!=='unknown'){const o=on?'off':'on';fx.append(el('span','','Not right?'),mk('It’s '+o,o))}
 else fx.append(el('span','','Which is it?'),mk('It’s on','on'),mk('It’s off','off'));
 const last=V.last&&V.last.code;
 document.querySelectorAll('[data-code]').forEach(e=>{const a=e.dataset.code===last;e.classList.toggle('on',a);const t=e.querySelector('.tag');if(t&&!e.classList.contains('busy'))t.textContent=a?'Last sent':''});
 const lb=V.buttons.find(b=>b.code===last);$('halo').className='halo '+(lb&&/multi|drift|flip/.test(fxFor(lb))?'multi':'warm');
 $('killed').hidden=!V.killed;
 if(!busy&&$('dock').dataset.k==='idle')idle();
 const s=V.schedule;if(syncSched){syncSched=false;$('s_enabled').checked=s.enabled;$('s_on').value=s.on;$('s_off').value=s.off}
 if(!update.done){const m=$('s_mode');m.textContent='';const n=el('option','','(no mode: power only)');n.value='';m.append(n);
  for(const b of V.buttons){const o=el('option','',b.label);o.value=b.code;m.append(o)}
  const bh=$('s_beh');for(const b of V.behaviours){const o=el('option','',b.label);o.value=b.code;bh.append(o)}
  $('s_mode').value=s.on_mode;$('s_beh').value=s.on_behaviour;update.done=true}
 $('s_sum').textContent=schedLine(s);$('sched').classList.toggle('run',!!(s.enabled&&(s.on||s.off)));
}
async function load(){try{const r=await fetch('/api/state',{cache:'no-store'});V=await r.json();const g=JSON.stringify([V.buttons,V.groups]);if(g!==sig){sig=g;build()}update()}
 catch(e){dock('err','Can’t reach the tree app.','It tries again when you come back to this screen.')}}
function okText(body,label,j){if(body.action==='mode')return 'Sent: '+label;
 if(body.action==='power')return 'Sent power. '+(V.power==='on'?'Probably on now.':V.power==='off'?'Probably off now.':'');
 if(body.action==='set-state')return 'Marked as '+body.value+'. Nothing was sent.';return j.message||'Done.'}
async function post(body,btn,label){
 if(busy)return;busy=true;const sends=body.action==='mode'||body.action==='power';
 document.body.classList.add('busy');if(sends)document.body.classList.add('sending');
 if(btn){btn.classList.add('busy');const t=btn.querySelector('.tag');if(t)t.textContent='Sending…'}
 document.querySelectorAll('.act').forEach(b=>{b.disabled=b!==btn});
 dock('busy',sends?'Sending '+(label||'power')+'…':'Saving…',sends?'Takes about 3 seconds.':'');
 let j=null;
 try{const r=await fetch('/api/do',{method:'POST',headers:{'Content-Type':'application/json','X-Tree':'1'},body:JSON.stringify(body)});j=await r.json()}catch(e){}
 if(body.action==='schedule')syncSched=true;
 busy=false;document.body.classList.remove('busy','sending');if(btn)btn.classList.remove('busy');document.querySelectorAll('.act').forEach(b=>{b.disabled=false});
 await load();
 if(!j)dock('err','Can’t reach the tree app.','Is the connection up?');
 else if(!j.ok){const m=j.message||'Failed.',i=m.indexOf('. ');dock('err',i>0?m.slice(0,i+1):m,i>0?m.slice(i+2):'')}
 else dock('ok',okText(body,label,j),'')}
$('power').onclick=()=>post({action:'power'},$('power'),'power');
$('save').onclick=()=>post({action:'schedule',enabled:$('s_enabled').checked,on:$('s_on').value,off:$('s_off').value,on_mode:$('s_mode').value,on_behaviour:$('s_beh').value},$('save'));
document.querySelectorAll('[data-clear]').forEach(b=>b.onclick=()=>{$(b.dataset.clear).value=''});
$('dock').addEventListener('click',e=>{if(!e.target.closest('a')&&$('dock').dataset.k!=='busy')idle()});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)load()});
setInterval(()=>{if(!document.hidden&&$('dock').dataset.k==='idle')idle()},30000);
load();
if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});
</script></body></html>"""

PAGE = (_head("Christmas Tree", "Tree", "/manifest.webmanifest") + "<style>" + BASE_CSS + MAIN_CSS + "</style></head>"
        + MAIN_BODY.replace("@HALO@", HALO).replace("@POWER@", POWER_SVG).replace("@CLOCK@", CLOCK_SVG).replace("@CHEV@", CHEV_SVG))

LAB_CSS = r"""
body{padding:0 0 calc(28px + env(safe-area-inset-bottom))}
.lh{position:sticky;top:0;z-index:5;padding:max(50px,calc(env(safe-area-inset-top) + 8px)) 16px 8px;background:rgba(8,16,12,.9);
 -webkit-backdrop-filter:blur(18px) saturate(1.3);backdrop-filter:blur(18px) saturate(1.3);box-shadow:0 1px 0 var(--line)}
.lhin,main{max-width:720px;margin:0 auto}
main{padding:0 16px}
.r1{display:flex;align-items:center;gap:6px;min-height:44px}
.r1 h1{font:700 21px/1 var(--hf);margin:0 auto 0 2px;letter-spacing:.2px}
.back{display:flex;align-items:center;min-height:44px;padding:0 8px 0 0;color:var(--amber);text-decoration:none;font-size:16px}
.back::before{content:"";width:9px;height:9px;border:solid currentColor;border-width:0 0 2px 2px;transform:rotate(45deg);margin:0 3px 0 5px}
.seg{display:flex;background:var(--s0);border-radius:12px;padding:3px;box-shadow:inset 0 0 0 1px var(--line)}
.seg button{position:relative;min-height:38px;padding:0 12px;border-radius:9px;font-size:14px;font-weight:600;color:var(--mute)}
.seg button::after{content:"";position:absolute;inset:-3px 0}
.seg button.on{background:var(--s3);color:var(--ink);box-shadow:0 1px 3px rgba(0,0,0,.45),inset 0 0 0 1px var(--line2)}
.r2{display:flex;gap:8px;margin-top:8px}
.r2 button{display:flex;align-items:center;justify-content:center;gap:8px;min-height:44px;padding:0 12px;border-radius:14px;background:var(--s2);box-shadow:inset 0 0 0 1px var(--line2);font-weight:600;font-size:15px;white-space:nowrap}
.r2 button:active{transform:scale(.98)}
.r2 svg{width:20px;height:20px;flex:none}
.wwb{flex:1.45}.lb{flex:1;min-width:0}.pwb{flex:none;width:48px;padding:0}
.wdot{width:10px;height:10px;border-radius:50%;background:var(--amber);box-shadow:0 0 8px var(--amber);flex:none}
.lb.on{color:var(--amber2);box-shadow:inset 0 0 0 1px rgba(255,196,119,.55);background:rgba(255,196,119,.08)}
.lb.on svg{animation:pulse 1.2s ease-in-out infinite}
@keyframes pulse{50%{opacity:.35}}
.recent{display:flex;align-items:center;gap:8px;margin-top:6px}
.recent[hidden]{display:none}
.rl{font:600 10.5px/1 var(--hf);text-transform:uppercase;letter-spacing:1.2px;color:var(--quiet);flex:none}
.rs{display:flex;gap:6px;overflow-x:auto;flex:1;padding:2px;margin:-2px;scrollbar-width:none}
.rs::-webkit-scrollbar{display:none}
.st{display:flex;align-items:center;gap:10px;min-height:24px;margin-top:5px;font-size:13.5px;color:var(--mute)}
.st span{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.st.err{color:var(--bad)}.st.err span{white-space:normal}
.st.busy span::before{content:"";display:inline-block;width:10px;height:10px;margin-right:8px;vertical-align:-1px;border-radius:50%;border:2px solid rgba(255,196,119,.25);border-top-color:var(--amber);animation:spin .8s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
.stnote{flex:none;min-height:44px;margin:-10px 0;padding:0 2px 0 12px;color:var(--amber);font-weight:600;font-size:13.5px}
.filters{display:flex;gap:8px;overflow-x:auto;margin:14px -16px 0;padding:2px 16px;scrollbar-width:none}
.filters::-webkit-scrollbar{display:none}
.chip{flex:none;display:flex;align-items:center;gap:7px;min-height:44px;padding:0 15px;border-radius:22px;background:var(--s1);box-shadow:inset 0 0 0 1px var(--line);font-size:14.5px;color:var(--mute)}
.chip small{font-size:12px;color:var(--quiet);font-variant-numeric:tabular-nums}
.chip.on{background:rgba(255,196,119,.13);box-shadow:inset 0 0 0 1px rgba(255,196,119,.55);color:var(--amber2)}
.chip.on small{color:var(--amber)}
.legend{display:flex;flex-wrap:wrap;gap:6px 12px;margin:14px 2px 0;font-size:12px;color:var(--mute)}
.legend span{display:flex;align-items:center;gap:6px}
.lead{margin:10px 2px 0;font-size:12.5px;color:var(--amber);line-height:1.4}
/* verdict colors: --vc mark, --vt tint, --vr ring; shared by the cells, the legend and the sheet's chips */
[data-v=faint]{--vc:#6f9fff;--vt:rgba(111,159,255,.15);--vr:rgba(111,159,255,.42)}
[data-v=bright]{--vc:#ffc477;--vt:rgba(255,196,119,.15);--vr:rgba(255,196,119,.45)}
[data-v=newmode]{--vc:#3fd27f;--vt:rgba(63,210,127,.14);--vr:rgba(63,210,127,.45)}
[data-v=same]{--vc:#3ccac2;--vt:rgba(60,202,194,.13);--vr:rgba(60,202,194,.42)}
[data-v=off]{--vc:#ff6d60;--vt:rgba(255,109,96,.15);--vr:rgba(255,109,96,.45)}
[data-v=unsure]{--vc:#b597ff;--vt:rgba(181,151,255,.15);--vr:rgba(181,151,255,.45)}
[data-v=nothing]{--vc:#5d6c64;--vt:var(--s0);--vr:rgba(255,255,255,.035)}
[data-a]{--vc:#93a199;--vt:var(--s0);--vr:rgba(255,255,255,.035)}
.blk{margin-top:16px}
.blk h3{display:flex;align-items:center;gap:8px;margin:0 2px 6px;font:600 11px/1 var(--mf);color:var(--quiet);letter-spacing:.4px}
.blk h3::after{content:"";flex:1;height:1px;background:var(--line)}
.grid{display:grid;grid-template-columns:repeat(8,1fr);gap:3px;margin:0 -8px}
@media(min-width:600px){.grid{gap:6px;margin:0}}
@media(min-width:900px){.lhin,main{max-width:980px}.grid{grid-template-columns:repeat(16,1fr)}.blk h3{margin-bottom:8px}}
.cb,.lg{position:relative;background:var(--vt,var(--s2));box-shadow:inset 0 0 0 1px var(--vr,var(--line2))}
.cb{display:grid;place-items:center;height:46px;border-radius:10px;overflow:hidden;font:600 15px/1 var(--hf);font-variant-numeric:tabular-nums;color:var(--ink);
 -webkit-user-select:none;user-select:none;-webkit-touch-callout:none;transition:transform .1s}
.cb:active{transform:scale(.94)}
.cb::before,.lg::before{content:"";position:absolute;left:5px;top:5px;width:6px;height:6px;border-radius:50%;background:var(--vc,transparent)}
.cb[data-v=nothing],.cb[data-a]{color:var(--quiet)}
.cb[data-v=nothing]:not([data-a])::before,.lg[data-v=nothing]::before{height:2px;width:8px;top:7px;border-radius:1px}
.cb[data-a=weak]::before,.lg[data-a=weak]::before{background:transparent;box-shadow:inset 0 0 0 1.5px var(--vc)}
.cb small{position:absolute;right:4px;bottom:3px;font:600 9.5px/1 var(--tf);color:var(--quiet);letter-spacing:-.2px}
.cb.hasnote::after{content:"";position:absolute;right:0;top:0;border-style:solid;border-width:0 9px 9px 0;border-color:transparent var(--amber) transparent transparent}
.cb.pressed .hx{box-shadow:0 2px 0 var(--amber);padding-bottom:1px}
.cb.sent{box-shadow:0 0 0 2px var(--amber),0 0 16px rgba(255,196,119,.5);animation:pulse 1s ease-in-out infinite}
.cb.rc{flex:none;width:50px;height:44px}
.lg{display:inline-block;width:16px;height:14px;border-radius:4px;overflow:hidden}
.lg.hasnote::after{content:"";position:absolute;right:0;top:0;border-style:solid;border-width:0 6px 6px 0;border-color:transparent var(--amber) transparent transparent}
.lg::before{left:3px;top:3px;width:5px;height:5px}
.empty{margin:18px 2px;color:var(--quiet);font-size:14px}
.heard{margin-top:14px;border-radius:16px;background:var(--s1);box-shadow:inset 0 0 0 1px var(--line);padding:4px 14px 8px}
.heard[hidden]{display:none}
.heard .hh{display:flex;align-items:center;justify-content:space-between;min-height:44px;font:600 15px var(--hf)}
.heard .hh button{color:var(--quiet);font-size:14px;min-height:44px;padding:0 2px 0 10px}
.hr{display:grid;grid-template-columns:auto 1fr;gap:2px 12px;align-items:baseline;padding:10px 0;border-top:1px solid var(--line);font-size:15px}
.hr b{font:700 17px/1.2 var(--mf);color:var(--amber)}
.hr .ht small{color:var(--quiet);margin-left:6px;font-size:13px}
.hr .hd{grid-column:2;color:var(--quiet);font-size:12.5px}
.lfoot{margin:26px 2px 0;font-size:13px;color:var(--quiet);line-height:1.45}
.lfoot a{color:var(--amber);text-decoration:none;display:inline-block;padding:10px 0}
#shade{position:fixed;inset:0;background:rgba(0,0,0,.62);z-index:30}
#shade[hidden],#sheet[hidden]{display:none}
#sheet{position:fixed;left:0;right:0;bottom:0;z-index:31;background:linear-gradient(180deg,#17251e,#111b16 140px);border-radius:24px 24px 0 0;
 box-shadow:0 -1px 0 var(--line2),0 -24px 60px rgba(0,0,0,.55);padding:8px 16px calc(14px + env(safe-area-inset-bottom));max-height:92vh;overflow:auto;overscroll-behavior:contain}
#sheet .in{max-width:560px;margin:0 auto}
.grab{width:38px;height:5px;border-radius:3px;background:rgba(255,255,255,.2);margin:2px auto 8px}
.shh{display:flex;align-items:flex-start;gap:12px}
.shh>div{flex:1;min-width:0}
.shh h3{font:700 25px/1.1 var(--hf);margin:6px 0 3px}
.x{width:40px;height:40px;border-radius:20px;background:var(--s3);display:grid;place-items:center;flex:none;color:var(--mute);position:relative}
.x::after{content:"";position:absolute;inset:-4px}
.x svg{width:18px;height:18px}
.tag{font-size:13px;color:var(--amber);line-height:1.35}
.tag:empty{display:none}
.hist{font-size:13px;color:var(--mute);margin-top:4px;line-height:1.35}
.hist:empty{display:none}
.vchips{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:14px}
.vc{display:flex;align-items:center;gap:10px;min-height:50px;padding:0 12px;border-radius:14px;background:var(--s2);box-shadow:inset 0 0 0 1px var(--line);font-size:15px;text-align:left;line-height:1.2}
.vc i{width:12px;height:12px;border-radius:50%;flex:none;box-shadow:inset 0 0 0 1.5px var(--vc,var(--quiet))}
.vc.on{background:var(--s3);box-shadow:inset 0 0 0 2px var(--vc,var(--ink));font-weight:600}
.vc.on i{background:var(--vc,var(--ink))}
textarea{display:block;width:100%;min-height:88px;margin-top:12px;background:var(--s0);border:1px solid var(--line2);border-radius:14px;padding:12px;font-size:16px;line-height:1.4;resize:vertical}
textarea::placeholder{color:var(--quiet)}
.adv{margin-top:4px}
.adv summary{display:flex;align-items:center;gap:6px;min-height:44px;color:var(--mute);font-size:14.5px}
.adv summary .chev{width:16px;height:16px}
.adv summary span{color:var(--amber)}
.ap{display:flex;gap:10px;padding-bottom:4px}
.ap label{flex:1;font-size:12.5px;color:var(--mute)}
.ap input{display:block;width:100%;margin-top:4px;background:var(--s0);border:1px solid var(--line2);border-radius:12px;padding:0 12px;min-height:44px;font:600 17px var(--mf);text-transform:lowercase}
.sst{min-height:22px;margin-top:6px;font-size:13.5px;color:var(--mute)}
.sst.err{color:var(--bad)}
.sb{display:flex;gap:8px;margin-top:4px}
.sb button{flex:1;min-height:54px;border-radius:14px;background:var(--s3);box-shadow:inset 0 0 0 1px var(--line2);font-weight:600;font-size:14.5px;line-height:1.2;padding:6px 10px}
.save2{display:block;width:100%;margin-top:8px;min-height:54px;border-radius:16px;background:linear-gradient(180deg,#ffd08f,#efa955);color:#2b1a05;font-weight:700;font-size:17px}
@media (prefers-reduced-motion:reduce){.cb.sent,.lb.on svg,.st.busy span::before{animation:none}*{transition:none!important}}
"""

LAB_BODY = r"""<body>
<header class=lh><div class=lhin>
 <div class=r1><a class=back href=/>Back</a><h1>Lab</h1><div class=seg id=styles role=group aria-label="Send style"></div></div>
 <div class=r2><button id=ww class=wwb><span class=wdot></span>Steady warm white</button><button id=pw class=pwb aria-label=Power>@POWER@</button><button id=listen class=lb>@WAVES@<span id=lt>Listen 60 s</span></button></div>
 <div id=recent class=recent hidden></div>
 <div class=st id=st role=status aria-live=polite><span></span></div>
</div></header>
<main>
<div id=killed class=killed hidden role=alert><div><b>The kill switch is on.</b> Nothing will be sent until it is removed.</div></div>
<div id=heard class=heard hidden></div>
<div class=filters id=filters></div>
<div class=legend id=legend></div>
<p class=lead>A faint flash only means the tree heard the packet. Only something more than that is a find.</p>
<div id=groups></div>
<footer class=lfoot><p>Tap a code to send it; press and hold (or right-click) to note what it did. Arg, param and B are under Advanced in the note. Listen 60 s: press buttons in the stock app, then see their codes here.<br><a href=/lab/notes.txt>Export the notes</a></p></footer>
</main>
<div id=shade hidden></div>
<div id=sheet hidden role=dialog aria-modal=true aria-labelledby=sh_title><div class=in>
 <div class=grab></div>
 <div class=shh><div><h3 id=sh_title></h3><div class=tag id=sh_tag></div><div class=hist id=sh_hist></div></div><button id=sh_close class=x aria-label=Close>@X@</button></div>
 <div class=vchips id=sh_chips></div>
 <textarea id=sh_note placeholder="What did you see?" maxlength=1000></textarea>
 <details class=adv id=sh_adv><summary>@CHEV@Advanced <span id=sh_advs></span></summary>
  <div class=ap><label>arg (hex)<input id=sh_arg maxlength=2 autocapitalize=off autocomplete=off spellcheck=false></label><label>param (hex)<input id=sh_param maxlength=2 autocapitalize=off autocomplete=off spellcheck=false></label><label>B (hex)<input id=sh_b maxlength=2 autocapitalize=off autocomplete=off spellcheck=false></label></div></details>
 <div class=sst id=sh_st role=status></div>
 <div class=sb><button id=sh_send>Send again</button><button id=sh_reset>Send, then steady warm white after 6 s</button></div>
 <button id=sh_save class=save2>Save</button>
</div></div>
<script>
const $=id=>document.getElementById(id);
const VER=[['','untested'],['nothing','nothing'],['faint','heard, no effect'],['bright','bright flash'],['newmode','new mode'],['same','same as a known mode'],['off','turns off'],['unsure','unsure']];
const FILTERS=[['all','All'],['untested','Untested'],['did','Did more than flash'],['unsure','Unsure'],['nothing','Nothing']];
const DID=['bright','newmode','same','off'];
const STYLES=[['phone','Phone','phone style'],['published','Published','published style']];
const HINT='Tap a code to send it. Press and hold for its note.';
function store(k,v){try{if(v===undefined)return localStorage.getItem(k);localStorage.setItem(k,v)}catch(e){return null}}
let N={},R=[],pinned=new Set(),filter='all',cur=null,curV='',inflight=false,tt=null,lastSent=null,style=store('treeStyle')||'';
function el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e}
function status(t,kind,code){
 const s=$('st');s.className='st'+(kind?' '+kind:'');s.textContent='';s.append(el('span','',t));
 if(code!=null){const b=el('button','stnote','Add note');b.onclick=()=>openSheet(code);s.append(b)}
 const h=$('sh_st');h.className='sst'+(kind==='err'?' err':'');h.textContent=kind==='hint'?'':t}
function rest(){clearTimeout(tt);if(lastSent!==null)status('Last sent '+hex(lastSent),'',lastSent);else status(HINT,'hint')}
function toast(t,err){status(t,err?'err':'');clearTimeout(tt);if(!err)tt=setTimeout(rest,2600)}      // an error stays until tapped or the next action
const hex=c=>'0x'+c.toString(16).toUpperCase().padStart(2,'0');
const key=c=>'0x'+c.toString(16).padStart(2,'0');
const NOREACH='Can’t reach the tree app. Is the connection up?';
async function api(body){const r=await fetch('/api/do',{method:'POST',headers:{'Content-Type':'application/json','X-Tree':'1'},body:JSON.stringify(body)});return r.json()}
function styles(){const w=$('styles');w.textContent='';
 for(const [k,l,full] of STYLES){const b=el('button',k===style?'on':'',l);b.setAttribute('aria-pressed',String(k===style));b.setAttribute('aria-label',full);b.title='Send in the '+full;
  b.onclick=()=>{style=k;store('treeStyle',k);styles()};w.append(b)}}
function legend(){const w=$('legend');if(w.childNodes.length)return;
 const add=(attrs,label,cls)=>{const s=el('span'),i=el('i','lg'+(cls||''));for(const k in attrs)i.dataset[k]=attrs[k];s.append(i,label);w.append(s)};
 add({},'untested');add({a:'firm'},'assumed no effect');
 for(const [k,l] of VER.slice(1))add({v:k},k==='same'?'same as known':l);add({},'your note',' hasnote')}
async function load(){try{const r=await fetch('/api/lab',{cache:'no-store'});const j=await r.json();N=j.codes;R=j.recent||[];$('killed').hidden=!j.killed;if(!style)style=j.style||'phone';styles();draw()}catch(e){toast(NOREACH,true)}}
function match(e,f){const v=e.verdict;if(f==='all')return true;if(f==='untested')return !(e.presses>0)&&!e.assumed&&(!v||(e.prefilled&&!/^(app button|power)/.test(e.note||'')));if(f==='did')return !e.prefilled&&DID.includes(v);if(f==='nothing')return v==='nothing'||!!e.assumed;return v===f}
function shown(e,c){if(pinned.has(c))return true;return match(e,filter)}
function draw(){
 const f=$('filters'),fl=f.scrollLeft;f.textContent='';
 for(const [k,l] of FILTERS){let n=0;for(let c=0;c<256;c++)if(match(N[key(c)],k))n++;
  const b=el('button','chip'+(k===filter?' on':''));b.setAttribute('aria-pressed',String(k===filter));b.append(el('span','',l),el('small','',String(n)));
  b.onclick=()=>{filter=k;pinned.clear();draw()};f.append(b)}
 f.scrollLeft=fl;legend();recent();
 const g=$('groups');g.textContent='';let any=false;
 for(let base=0;base<256;base+=16){
  const cells=[];for(let c=base;c<base+16;c++){const e=N[key(c)];if(shown(e,c))cells.push(c)}
  if(!cells.length)continue;any=true;
  const blk=el('section','blk');blk.append(el('h3','',hex(base)+' – '+hex(base+15)));
  const grid=el('div','grid');for(const c of cells)grid.append(cell(c));blk.append(grid);g.append(blk)}
 if(!any)g.append(el('p','empty','No codes here yet.'));
}
function recent(){
 const w=$('recent'),old=w.querySelector('.rs'),sl=old?old.scrollLeft:0;w.textContent='';w.hidden=!R.length;if(!R.length)return;
 const s=el('div','rs');for(const r of R){const c=parseInt(r.code,16);if(N[key(c)])s.append(cell(c,true))}
 w.append(el('span','rl','Recent'),s);s.scrollLeft=sl}
function describe(e){const l=VER.find(x=>x[0]===e.verdict);let t=e.verdict?l[1]:e.assumed?e.assumed_text:'untested';
 if(e.presses&&!e.assumed)t+=', pressed '+e.presses+(e.presses===1?' time':' times');if(e.note)t+='. '+e.note;return t}
function cell(c,strip){
 const e=N[key(c)],b=el('button','cb'+(strip?' rc':'')+(e.note&&!e.prefilled?' hasnote':''));b.dataset.v=e.verdict||(e.assumed?'nothing':'');if(e.assumed)b.dataset.a=e.assumed;
 b.dataset.c=c;if(!strip)b.id='c'+c;if(pinned.has(c))b.classList.add('pressed');
 b.title=hex(c)+': '+describe(e);b.setAttribute('aria-label',hex(c)+', '+describe(e));
 b.append(el('span','hx',hex(c).slice(2)));if(e.presses)b.append(el('small','',e.presses+'×'));
 let timer=null,long=false;
 const start=()=>{long=false;timer=setTimeout(()=>{long=true;openSheet(c)},550)},stop=()=>clearTimeout(timer);
 b.addEventListener('touchstart',start,{passive:true});b.addEventListener('touchend',stop);b.addEventListener('touchmove',stop);b.addEventListener('touchcancel',stop);
 b.addEventListener('contextmenu',ev=>{ev.preventDefault();openSheet(c)});
 b.onclick=()=>{if(long){long=false;return}send(c)};
 return b}
async function send(c){
 if(inflight){toast('Still sending, wait a moment…',true);return false}
 inflight=true;const e=N[key(c)];clearTimeout(tt);status('Sending '+hex(c)+'… (about 3 seconds)','busy');
 pinned.add(c);const bs=document.querySelectorAll('[data-c="'+c+'"]');bs.forEach(x=>x.classList.add('sent'));
 let ok=false;
 try{const j=await api({action:'raw',code:c,arg:e.arg,param:e.param,b:e.b,style});ok=j.ok;if(j.ok){lastSent=c;clearTimeout(tt);status('Sent '+hex(c),'',c)}else toast(j.message||'Failed.',true)}catch(x){toast(NOREACH,true)}
 bs.forEach(x=>x.classList.remove('sent'));inflight=false;if(ok)await load();else draw();return ok}
async function mode(name,label){
 if(inflight){toast('Still sending, wait a moment…',true);return}
 inflight=true;clearTimeout(tt);status('Sending '+label+'…','busy');
 try{const j=await api(name==='power'?{action:'power',style}:{action:'mode',name,style});toast(j.ok?label+' sent':(j.message||'Failed.'),!j.ok)}catch(x){toast(NOREACH,true)}
 inflight=false}
$('ww').onclick=()=>mode('steady-ww','Steady warm white');$('pw').onclick=()=>mode('power','Power');
function adv(){const d=[];for(const [id,lab,def] of [['sh_arg','arg','ff'],['sh_param','param','08'],['sh_b','B','01']]){const v=$(id).value.trim().toLowerCase();if(v&&v.padStart(2,'0')!==def)d.push(lab+' '+v)}
 $('sh_advs').textContent=d.length?'· '+d.join(', '):'';return d.length}
function openSheet(c){
 cur=c;const e=N[key(c)];curV=e.verdict;$('sh_title').textContent='Code '+hex(c);
 $('sh_tag').textContent=e.assumed?e.assumed_text:(e.prefilled?'Pre-filled from one tree: confirm on yours.':'');$('sh_hist').textContent=e.history||'';
 $('sh_note').value=e.note;$('sh_arg').value=e.arg;$('sh_param').value=e.param;$('sh_b').value=e.b;chips();$('sh_adv').open=adv()>0;$('sh_st').textContent='';
 $('shade').hidden=false;$('sheet').hidden=false;$('sheet').scrollTop=0}
function chips(){const w=$('sh_chips');w.textContent='';for(const [k,l] of VER){const b=el('button','vc'+(k===curV?' on':''));b.dataset.v=k;b.setAttribute('aria-pressed',String(k===curV));b.append(el('i'),l);b.onclick=()=>{curV=k;chips()};w.append(b)}}
function closeSheet(){$('shade').hidden=true;$('sheet').hidden=true;cur=null}
async function save(){
 if(cur===null)return false;
 const body={action:'lab-note',code:cur,verdict:curV,note:$('sh_note').value,arg:$('sh_arg').value.trim()||'ff',param:$('sh_param').value.trim()||'08',b:$('sh_b').value.trim()||'01'};
 try{const j=await api(body);if(!j.ok){toast(j.message||'Not saved.',true);return false}
  N[key(cur)]=Object.assign({},N[key(cur)],{verdict:body.verdict,note:body.note,arg:body.arg.toLowerCase().padStart(2,'0'),param:body.param.toLowerCase().padStart(2,'0'),b:body.b.toLowerCase().padStart(2,'0'),prefilled:false,assumed:(body.verdict||body.note)?'':N[key(cur)].assumed,history:''});return true}
 catch(x){toast(NOREACH,true);return false}}
$('sh_save').onclick=async()=>{const c=cur;if(await save()){toast('Saved '+hex(c));closeSheet();draw()}};
$('sh_close').onclick=closeSheet;$('shade').onclick=closeSheet;
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&cur!==null)closeSheet()});
$('st').addEventListener('click',e=>{if(!inflight&&$('st').classList.contains('err')&&!e.target.closest('button'))rest()});
['sh_arg','sh_param','sh_b'].forEach(id=>$(id).addEventListener('input',adv));
$('sh_send').onclick=async()=>{const c=cur;if(await save()){draw();await send(c)}};
$('sh_reset').onclick=async()=>{const c=cur;if(!(await save()))return;draw();if(await send(c)){toast('Resetting to steady warm white in 6 s…');await new Promise(r=>setTimeout(r,6000));await mode('steady-ww','Steady warm white')}};
$('listen').onclick=async()=>{
 if(inflight){toast('Busy, wait a moment…',true);return}
 inflight=true;const bt=$('listen'),lt=$('lt'),h=$('heard');bt.disabled=true;bt.classList.add('on');h.textContent='';h.hidden=true;let left=60;
 clearTimeout(tt);status('Listening: press buttons in the stock app now.','busy');
 const tick=setInterval(()=>{left--;lt.textContent='Listening '+Math.max(left,0)+' s'},1000);lt.textContent='Listening 60 s';
 try{const j=await api({action:'listen',seconds:60});toast(j.message||'Done.',!j.ok);const rows=j.presses||[];
  if(j.ok||rows.length){const hh=el('div','hh');const x=el('button','','Hide');x.onclick=()=>{h.hidden=true};hh.append(el('span','','Heard from the stock app'),x);h.append(hh);
   for(const r of rows){const d=el('div','hr');const t=el('span','ht',r.label||'unknown button');t.append(el('small','',r.time+(r.count>1?' · ×'+r.count:'')));
    d.append(el('b','',r.command),t,el('span','hd','A '+r.A+', B '+r.B+', arg '+r.arg+', param '+r.param+', ident '+r.ident+' ('+r.form+' form)'));h.append(d)}
   if(j.ok&&!rows.length)h.append(el('p','empty','Nothing heard.'));h.hidden=false;h.scrollIntoView({block:'nearest',behavior:'smooth'})}}
 catch(x){toast(NOREACH,true)}
 clearInterval(tick);bt.disabled=false;bt.classList.remove('on');lt.textContent='Listen 60 s';inflight=false};
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&cur===null)load()});
rest();load();
</script></body></html>"""

WAVES_SVG = ('<svg class=ico viewBox="0 0 24 24" aria-hidden=true><path d="M8.5 8.5a5 5 0 0 0 0 7"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/>'
             '<path d="M5.6 5.6a9 9 0 0 0 0 12.8"/><path d="M18.4 5.6a9 9 0 0 1 0 12.8"/><circle cx="12" cy="12" r="1.3"/></svg>')
X_SVG = '<svg class=ico viewBox="0 0 24 24" aria-hidden=true><path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/></svg>'

LAB_PAGE = (_head("Tree Lab", "Tree Lab", "/lab.webmanifest") + "<style>" + BASE_CSS + LAB_CSS + "</style></head>"
            + LAB_BODY.replace("@POWER@", POWER_SVG).replace("@WAVES@", WAVES_SVG).replace("@X@", X_SVG).replace("@CHEV@", CHEV_SVG))

ICONS = {}


def log(text):
    try:
        path = os.path.join(MODULE, "logs", "tree-app.log")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (datetime.datetime.now().replace(microsecond=0).isoformat(), text))
    except OSError:
        pass


def configured_port():
    try:
        return int(tree_core.tree.load_settings()["app"]["port"])
    except (OSError, KeyError, TypeError, ValueError):
        return DEFAULT_PORT


class Handler(BaseHTTPRequestHandler):
    server_version = "ChristmasTree/1"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def send(self, code, body, ctype="text/html; charset=utf-8", cache="no-store"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        try:
            if path == "/":
                return self.send(200, PAGE)
            if path == "/lab":
                return self.send(200, LAB_PAGE)
            if path == "/api/lab":
                return self.send(200, json.dumps({"codes": tree_lab.notes(), "recent": tree_lab.recent(), "style": tree_core.tree.style_of(None, tree_core.tree.load_settings()), "killed": os.path.exists(tree_core.tree.DISABLED)}), "application/json")
            if path == "/lab/notes.json":
                return self.send(200, json.dumps(tree_lab.interesting(), indent=1, sort_keys=True), "application/json")
            if path == "/lab/notes.txt":
                return self.send(200, tree_lab.export_text(), "text/plain; charset=utf-8")
            if path == "/api/state":
                return self.send(200, json.dumps(tree_core.view()), "application/json")
            if path == "/api/health":
                return self.send(200, json.dumps({"ok": True}), "application/json")
            if path == "/lab.webmanifest":
                lab = dict(MANIFEST, name="Tree Lab", short_name="Tree Lab", start_url="/lab", id="/lab")
                return self.send(200, json.dumps(lab), "application/manifest+json", "public, max-age=300")
            if path == "/manifest.webmanifest":
                return self.send(200, json.dumps(MANIFEST), "application/manifest+json", "public, max-age=3600")
            if path == "/icon.svg":
                return self.send(200, tree_icon.SVG, "image/svg+xml", "public, max-age=86400")
            if path in ("/icon-192.png", "/icon-512.png", "/apple-touch-icon.png"):
                size = {"/icon-192.png": 192, "/icon-512.png": 512, "/apple-touch-icon.png": 180}[path]
                return self.send(200, ICONS.get(size) or ICONS.setdefault(size, tree_icon.png(size)), "image/png", "public, max-age=86400")
            if path == "/sw.js":
                return self.send(200, SW, "application/javascript", "no-cache")
            return self.send(404, "Not found", "text/plain; charset=utf-8")
        except Exception as ex:
            log("error on %s: %r" % (path, ex))
            return self.send(500, "Something went wrong", "text/plain; charset=utf-8")

    do_HEAD = do_GET

    def _drain(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n and not getattr(self, "_body_read", False):
                self.rfile.read(min(n, 65536))
        except (ValueError, OSError):
            pass
        self.close_connection = True

    def _body(self):
        """The request's JSON body, or (None, a refusal). Only application/json, small, same origin, with the app's own header."""
        if self.headers.get("X-Tree") != "1":
            return None, (403, "Not from the app.")
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return None, (415, "JSON only.")
        origin, host = self.headers.get("Origin"), self.headers.get("Host")
        if origin and urllib.parse.urlsplit(origin).netloc != host:
            return None, (403, "Wrong origin.")
        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
            return None, (403, "Wrong origin.")
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return None, (400, "Bad length.")
        if n > MAX_BODY:
            return None, (413, "Too large.")
        raw = self.rfile.read(n)
        self._body_read = True
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            return None, (400, "Bad JSON.")
        return (body, None) if isinstance(body, dict) else (None, (400, "Bad JSON."))

    def do_POST(self):
        self._body_read = False
        path = self.path.split("?", 1)[0]
        if path != "/api/do":
            self._drain()
            return self.send(405, "GET only", "text/plain; charset=utf-8")
        payload, refused = self._body()
        if refused:
            self._drain()
            return self.send(refused[0], json.dumps({"ok": False, "message": refused[1]}), "application/json")
        try:
            if payload.get("action") == "lab-note":      # notes never wait behind a send or a listen
                with _NOTES:
                    code, out = tree_core.act(payload)
            else:
                with _SENDING:
                    code, out = tree_core.act(payload)
        except Exception as ex:
            log("action error: %r" % (ex,))
            code, out = 500, {"ok": False, "message": "Something went wrong; see the app log."}
        log("%s -> %s %s" % (json.dumps(payload, sort_keys=True), code, out.get("message")))
        self.send(code, json.dumps(out), "application/json")

    def _no(self):
        self._drain()
        self.send(405, "GET only", "text/plain; charset=utf-8")

    do_PUT = do_DELETE = do_PATCH = _no


def make_server(host="127.0.0.1", port=0):
    return ThreadingHTTPServer((host, port), Handler)


def main(argv=None):
    p = argparse.ArgumentParser(prog="tree_app.py", description=__doc__.splitlines()[0])
    p.add_argument("--port", type=int, default=None)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--check", action="store_true")
    args = p.parse_args(argv)
    if args.check:
        print(json.dumps(tree_core.view(), indent=1))
        return 0
    port = args.port if args.port is not None else configured_port()
    srv = make_server(args.host, port)
    log("serving on %s:%s" % (args.host, port))
    print("Christmas Tree app on http://%s:%s" % (args.host, port), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
