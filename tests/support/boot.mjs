// Boots the dashboard's script against a stub DOM and the payloads the API really serves,
// then reports how much the Desk actually rendered.
//
// The page is one HTML file with no build step. `node --check` proves it parses and the
// render tests prove each panel builds its HTML, but neither runs paint(), and paint() is
// where a missing declaration kills everything: it throws inside a requestAnimationFrame
// callback, nothing catches it, and the static shell still draws. The user sees a sidebar
// and an empty middle, and the server log is clean.
//
//   node tests/support/boot.js dashboard/dashboard.html <dir-of-api-json>
import fs from "node:fs";
import path from "node:path";
import {pathToFileURL} from "node:url";
const page = process.argv[2];
const html = fs.readFileSync(page, "utf8");
const ids = new Set([...html.matchAll(/id="([^"]+)"/g)].map(m => m[1]));
// the page loads one module and the browser does the rest of the importing
const entry = /<script[^>]*src="\/static\/([\w.-]+)"/.exec(html);
const el = () => ({ _h: null, hidden: false, textContent: "", value: "", innerHTML: "",
  dataset: {}, classList: {add(){}, remove(){}, toggle(){}, contains(){return false}},
  style: {}, setAttribute(){}, getAttribute(){return null}, removeAttribute(){},
  addEventListener(){}, appendChild(){}, remove(){}, focus(){}, closest(){return null},
  querySelector(){return null}, querySelectorAll(){return []}, matches(){return false},
  getBoundingClientRect(){return {top:0,left:0,width:0,height:0,bottom:0,right:0}},
  scrollIntoView(){}, isConnected: true, setSelectionRange(){} });
const made = {};
global.document = {
  documentElement: el(), body: Object.assign(el(), {dataset: {}}), head: el(),
  querySelector: sel => { const m = /^#([\w-]+)$/.exec(sel); if (m) return ids.has(m[1]) ? (made[m[1]] ||= el()) : null; return el(); },
  querySelectorAll: () => [], getElementById: id => ids.has(id) ? (made[id] ||= el()) : null,
  createElement: el, addEventListener(){}, createTextNode: () => el(),
};
global.window = global; global.self = global;
global.location = {hash: "", href: "http://127.0.0.1:8765/", host: "127.0.0.1:8765"};
global.history = {replaceState(){}, pushState(){}};
global.localStorage = {getItem: () => null, setItem(){}, removeItem(){}};
// node defines navigator as a getter, so it has to be replaced rather than assigned
Object.defineProperty(global, "navigator", {configurable: true, writable: true,
  value: {clipboard: {writeText(){}}, permissions: {query: async () => ({state: "denied"})}}});
const API = process.argv[3];
global.fetch = async (url) => {
  const name = String(url).replace(/^.*\/api\//, "").replace(/\?.*$/, "").replace(/\//g, "-");
  let body = {};
  try { body = JSON.parse(fs.readFileSync(path.join(API, name + ".json"), "utf8")); }
  catch (e){ /* an endpoint this run does not have */ }
  return {ok: true, status: 200, json: async () => body, text: async () => JSON.stringify(body)};
};
global.EventSource = function(){ this.addEventListener = () => {}; this.close = () => {}; };
global.Notification = function(){}; global.Notification.permission = "default";
global.AudioContext = function(){ this.createOscillator = () => ({connect(){},start(){},stop(){},frequency:{value:0}});
  this.createGain = () => ({connect(){},gain:{value:0,setValueAtTime(){},exponentialRampToValueAtTime(){}}});
  this.destination = {}; this.currentTime = 0; };
global.requestAnimationFrame = fn => { try { fn(); } catch (e){ console.log("RAF THREW: " + e.message + "\n  " + (e.stack||"").split("\n")[1]); } };
global.matchMedia = () => ({matches: false, addEventListener(){}, addListener(){}});
global.CSS = {escape: s => s};
global.getComputedStyle = () => ({getPropertyValue: () => ""});
global.scrollTo = () => {}; global.addEventListener = () => {};
global.setInterval = () => 0;            // a live page's timers would hold node open
global.setTimeout = (fn) => { try { fn(); } catch (e){ console.log("TIMER THREW: " + e.message); } return 0; };
const errs = [];
process.on("unhandledRejection", e => errs.push("unhandled rejection: " + (e && e.message || e)));
const mod = pathToFileURL(path.join(path.dirname(page), "static", entry[1])).href;
try { await import(mod); }
catch (e){ console.log("BOOT THREW: " + e.message + "\n" + (e.stack || "").split("\n").slice(0, 5).join("\n")); process.exit(1); }
setImmediate(() => setImmediate(() => setImmediate(() => {
  const desk = made["desk"];
  console.log("desk innerHTML:", desk ? desk.innerHTML.length + " chars" : "ELEMENT MISSING");
  if (errs.length) console.log(errs.join("\n"));
  console.log(desk && desk.innerHTML.length > 100 ? "RENDERED" : "EMPTY");
  if (process.env.SHOW) console.log(desk.innerHTML.slice(0, 600));
})));
