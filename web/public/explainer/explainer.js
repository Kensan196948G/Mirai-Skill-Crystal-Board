"use strict";
/* ---------- 読者ごとの内容（README の記述に基づく） ---------- */
const AUD = {
  site: {tab:"🏗️ 現場管理者・代理人・所長", title:"現場管理者・代理人・所長の方へ",
    who:"若手の技を現場で育て、認める側にもなる立場です。",
    pts:[["育てる","若手が何を学べばよいかが、盤で分かります。"],["認める","担当の専門者・上司として、申請を確かめて認めます。"],["守る","自分の申請は自分で認められません。順位づけにも使いません。"]],
    rows:[["battle","現場の戦い","現場の不具合を魔物に見立てた練習。構えに合った技を選び、集中の輪で力を乗せる。前提の灯が足りない技は挑めない。","若手が、現場の不具合への備えを試せます。"],
          ["rite","認定の儀","申請と認定票を確かめ、妥当と認める。または理由を添えて差し戻す。","あなたが認める側です。灯は、あなたが認めたときだけともります。"],
          ["mentor","師匠を探す","技の言葉から、公開を承諾した相談先を最大3名。","困ったとき、社内の相談先が見つかります。"],
          ["map","技術の見取り図","技ごとの人数。不足、特定の1名に依存、継承が進行中。個人は出さない。","自分の現場の技の偏りを、人数で見渡せます。"]],
    note:"まず開く画面は「認定の儀」です。申請が届いたら、内容を確かめて、認めるか差し戻します。"},
  tech: {tab:"🔬 技術者・研究者", title:"技術者・研究者の方へ",
    who:"技のつながりと、判定のしくみに関心のある立場です。",
    pts:[["技の地図","技は前提の線でつながり、Lv1の基本からLv4の深層まで段階があります。"],["規則で判定","認定票は規則でまとめます。AIの推奨は判断の材料です。"],["共有の技","同じ技が複数の部門に出てもよく、共有の印がつきます。"]],
    rows:[["board","スフィア盤","部門を角度、深さを下の層にした3D風の盤。技を選ぶと前提の枝が開く。ドラッグか矢印キーで回せる。","技の前提と深まりを、立体で見られます。"],
          ["book","技師の書・スフィアシート","灯った結晶、灯の合計、称号。個人のスキル台帳として、前提の充足や次に取る灯も。","自分の到達点と、次の一手が分かります。"],
          ["wish","こうなりたい","なりたい姿から、取る技と順番を金色の線で示す。AIが使えないときは規則で提案。","学ぶ順番を、盤の上で確かめられます。"],
          ["version","設計書","要件定義書、詳細仕様書、詳細設計書、AI機能詳細設計書、WebUI機能詳細設計書。","根拠と設計を読めます。"]],
    note:"AIへの入力は検査とマスキングを通り、停止スイッチで止められます。AIが使えないときは、決められた規則に切り替わります。"},
  exec: {tab:"📈 経営層", title:"経営層の方へ",
    who:"会社の技の偏りと、継承のリスクを見たい立場です。",
    pts:[["人数で見る","見取り図は人数の集計だけ。少人数の実データは出しません。"],["途絶を知る","技ごとに、あと何年で途絶えるかが分かります。"],["評価に使わない","順位づけや人事評価には使わないと決めています。"]],
    rows:[["map","技術の見取り図","技ごとの人数。不足、特定の1名に依存、継承が進行中。本部×段階の人数も。","どの技が薄いかを、人数で見渡せます。"],
          ["map","技術継承","保有、一人でできる人、教えられる人、後継、あと何年で途絶えるか。年数は本人の申告から出し、未入力なら出さない。","退職や世代交代で失われる技を、早めに知れます。"],
          ["norank","個人は見えない","経営・WGには人数の集計だけ。個人名・個人の灯・個人のシートは出さない。","安心して現場に広げられます。"],
          ["admin","現在の状況","表記は「本番リリース」ですが、リリース判断の記録は NOT READY のままです。人の受入 HA-01〜05 が残っています。","READY や条件付きの受け入れは、人が記録します。"]],
    note:"個人のシートを上司や経営が見る機能は、ありません。本人の成長と、人数の集計までです。"},
  it: {tab:"💻 IT・DX推進担当者", title:"IT・DX推進担当者の方へ",
    who:"導入、運用、セキュリティを引き受ける立場です。",
    pts:[["入口は Access","すべての要求に Cloudflare Access の署名つきトークンが要ります。"],["分けて守る","AIエージェントの権限は、API の表と DB の権限の両方で絞ります。"],["追記だけ","灯の履歴と操作ログは追記だけです。"]],
    rows:[["guard","認証と認可","署名・aud・iss・exp を検証し、1つでも違えば 401。人は役割表、エージェントはアカウント表と /agent/ 以下だけ。","入口の確認が、アプリの内側でも行われます。"],
          ["chain","記録","灯の履歴と操作ログは、UPDATE・DELETE・TRUNCATE を DB の引き金が拒否。操作ログは hash の連鎖。","改ざんを検出できます。"],
          ["admin","構成と運用","FastAPI、PostgreSQL、TypeScript の画面。Docker は使わず systemd。公開は publish.sh、確認は verify.sh。","Runbook に、起動・戻し・502 の復旧手順があります。"],
          ["version","品質","CI で api・画面・e2e・依存の監査・秘密の検査を実行。","変更のたびに自動で確かめます。"]],
    note:"秘密の値は、レポジトリに入れません。手元の値は ~/.config/mscb/ に置きます。"},
  back: {tab:"🏢 本社・支店 内勤管理者", title:"本社・支店の内勤管理者の方へ",
    who:"役割、盤の更新、日々の運用を支える立場です。",
    pts:[["役割を決める","役割と認定者、兼務の確認を管理します。"],["版で変える","更新案を承認して公開。戻しても灯の履歴は消えません。"],["人数で見る","本部×段階の人数で、育成の偏りを見られます。"]],
    rows:[["admin","管理","役割と認定者、AIの停止スイッチ、操作ログ、兼務の確認。","運用の入口です。"],
          ["version","盤の版","更新案、承認、公開の順。前の版に戻しても、灯の履歴は消えない。","盤の変更を、安全に出せます。"],
          ["map","技術の見取り図","本部×段階、所属本部×段階の人数。仮データを含むあいだは出さない。","支店ごとの育成の偏りが分かります。"],
          ["book","スフィアシート","個人のスキル台帳。本人だけが見られる。","個人の台帳は、あなたにも見えません。"]],
    note:"HUD の「反映」で、公開版を取り直せます。開いたままでも、30秒ごとに版を見て、変わっていれば知らせます。"}
};
const ORDER = ["site","tech","exec","it","back"];
const SAY = [[/~\/\.config\/mscb\//g,"ホームの、コンフィグ、エムエスシービー、フォルダー"],[/publish\.sh/g,"パブリッシュ、シェル"],[/verify\.sh/g,"ベリファイ、シェル"],[/\/agent\//g,"エージェント"],[/FastAPI/g,"ファスト、エーピーアイ"],[/PostgreSQL/g,"ポストグレス、エスキューエル"],[/TypeScript/g,"タイプスクリプト"],[/Docker/g,"ドッカー"],[/systemd/g,"システムディー"],[/Runbook/g,"ランブック"],[/Cloudflare/g,"クラウドフレア"],[/\bAccess\b/g,"アクセス"],[/\bhash\b/g,"ハッシュ"],[/UPDATE/g,"アップデート"],[/DELETE/g,"デリート"],[/TRUNCATE/g,"トランケート"],[/HUD/g,"エイチユーディー"],[/3D/g,"スリーディー"],[/\bDX\b/g,"ディーエックス"],[/\bIT\b/g,"アイティー"],[/WebUI/g,"ウェブユーアイ"],[/\be2e\b/g,"イーツーイー"],[/\b502\b/g,"ごーまるに"],[/\bapi\b/g,"エーピーアイ"],[/\baud\b/g,"オーディー"],[/\biss\b/g,"アイエスエス"],[/\bexp\b/g,"イクスピー"],[/NOT READY/g,"ノット、レディ"],[/\bREADY\b/g,"レディ"],[/技晶盤/g,"ぎしょうばん"],[/灯/g,"あかり"],[/WG/g,"ダブリュージー"],[/AI/g,"エーアイ"],[/HA-01〜05/g,"エイチエー、ゼロイチからゼロゴ"],[/Lv(\d)/g,"レベル$1"],[/API/g,"エーピーアイ"],[/DB/g,"ディービー"],[/CI/g,"シーアイ"],[/401/g,"よんまるいち"],[/×/g,"かける"]];

/* ---------- 読者別の領域を作る ---------- */
let cur = localStorage.getItem("mscb-aud");
if (!AUD[cur]) cur = "site";
const $ = (s, r = document) => r.querySelector(s);
function renderAud() {
  const a = AUD[cur];
  $("#audTitle").textContent = a.title; $("#audWho").textContent = a.who;
  $("#audPts").innerHTML = a.pts.map((p, i) => `<div class="pt" id="pt${i}"><b>${p[0]}</b><br>${p[1]}</div>`).join("");
  $("#audRows").innerHTML = a.rows.map((r, i) => `<tr id="row${i}"><td class="i"><img src="icons/${r[0]}.svg" alt=""></td><td class="n">${r[1]}</td><td>${r[2]}<br><span class="sub">→ ${r[3]}</span></td></tr>`).join("");
  $("#audNote").textContent = a.note;
  document.querySelectorAll("[role=tab]").forEach(t => t.setAttribute("aria-selected", t.dataset.k === cur));
}
const tabs = $("#tabs");
ORDER.forEach(k => { const b = document.createElement("button"); b.setAttribute("role","tab"); b.className=""; b.dataset.k = k; b.textContent = AUD[k].tab; b.onclick = () => { stop(); cur = k; localStorage.setItem("mscb-aud", k); renderAud(); }; tabs.appendChild(b); });
renderAud();

/* ---------- 台本（対象の要素と、読み上げる文） ---------- */
function script() {
  const a = AUD[cur], c = [];
  const add = (sel, text, who) => c.push({sel, text, who: who || "解説"});
  add("#s1lead", "ようこそ。技晶盤は、土木建設の技を結晶に見立てた盤です。学んだ技を、灯としてともしていきます。");
  add("#s1lead", "若手は何を学べばよいかが分かり、ベテランの経験は会社に残り、会社は技の偏りを見渡せます。");
  add("#lights", "灯は四つあります。知識、実践経験、技能、そして指導能力です。");
  const f = document.querySelectorAll("#flow .step");
  add(f[0], "まず、若手技師が、現場の戦いに挑みます。魔物は、現場の不具合です。");
  add(f[1], "勝ったら、記録を添えて、認定を申請します。勝っただけでは、灯はともりません。");
  add(f[2], "担当の専門者や上司が、内容を確かめて認めます。ここは、人だけの仕事です。");
  add(f[3], "認められたときだけ、本人の盤で結晶が光り、音が鳴ります。");
  add("#rel-hub", "登場する人たちの関係です。真ん中が盤です。灯の履歴は、追記だけで、書き換えられません。");
  add("#rel-young", "若手技師は、戦って、申請します。");
  add("#rel-worker", "ワーカーは、規則で認定票をまとめます。");
  add("#rel-expert", "専門者と上司が認めると、灯が盤に記録されます。");
  add("#rel-ai", "エーアイは、推奨するだけです。灯をともすことは、できません。");
  add("#rel-exec", "経営と推進会議には、人数の集計だけが届きます。個人の盤は見えません。");
  add("#rel-admin", "管理者は、役割や、盤の版、エーアイの停止スイッチを扱います。");
  add("#audTitle", `ここからは、${a.title.replace("の方へ","")}の方向けです。${a.who}`, a.tab);
  a.pts.forEach((p, i) => add("#pt" + i, `${p[0]}。${p[1]}`, a.tab));
  a.rows.forEach((r, i) => add("#row" + i, `${r[1]}。${r[2]} ${r[3]}`, a.tab));
  add("#audNote", a.note, a.tab);
  add("#pr1", "最後に、四つの約束です。ひとつめ。灯をともせるのは、人だけです。");
  add("#pr2", "ふたつめ。順位づけや、人事評価には使いません。");
  add("#pr3", "みっつめ。エーアイは、人に残す操作ができません。");
  add("#pr4", "よっつめ。記録は、書き換えられません。以上です。ありがとうございました。");
  return c.map(x => ({...x, el: typeof x.sel === "string" ? $(x.sel) : x.sel}));
}
const speakable = t => SAY.reduce((s, [re, to]) => s.replace(re, to), t);

/* ---------- 音声（Web Speech API）。女性の日本語音声、七海を優先 ---------- */
const synth = window.speechSynthesis;
let voice = null;
const REC = window.MSCB_AUDIO || {};
const hasRec = Object.keys(REC).length > 0;
function pickVoice() {
  const vi0 = $("#voiceinfo");
  if (hasRec) { vi0.textContent = "声: 七海（収録した音声。どのブラウザーでも同じ声で鳴ります）"; vi0.className = ""; if (!synth) return; }
  if (!synth) return;
  const vs = synth.getVoices().filter(v => /^ja/i.test(v.lang) || /japan/i.test(v.name));
  const rank = v => /nanami|七海/i.test(v.name) ? 0 : /(haruka|ayumi|kyoko|o-ren|mizuki|female|女性)/i.test(v.name) ? 1 : /google/i.test(v.name) ? 2 : 3;
  vs.sort((a, b) => rank(a) - rank(b));
  voice = vs[0] || null;
  const vi = $("#voiceinfo");
  if (hasRec) return; // 収録音声が主。ブラウザーの音声は、収録の無い文の予備
  if (!voice) { vi.textContent = "日本語の音声が見つかりません。字幕とポインタだけで進みます（Edge なら七海が使えます）。"; vi.className = "warn"; }
  else if (rank(voice) === 0) { vi.textContent = "声: " + voice.name; vi.className = ""; }
  else { vi.textContent = "声: " + voice.name + "（七海が無い環境のため。Edge なら七海になります）"; vi.className = "warn"; }
}
if (synth) { pickVoice(); synth.onvoiceschanged = pickVoice; } else if (hasRec) { pickVoice(); } else { $("#voiceinfo").textContent = "このブラウザーは音声の読み上げに未対応です。字幕とポインタだけで進みます。"; $("#voiceinfo").className = "warn"; }

/* ---------- 再生と、ポインタの追尾 ---------- */
const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
const ptr = $("#ptr"), capT = $("#captext"), capW = $("#capwho"), bar = $("#prog i");
const audioEl = new Audio(); audioEl.preservesPitch = true;
function stopAudio() { audioEl.onended = audioEl.ontimeupdate = audioEl.onerror = null; audioEl.pause(); }
let list = [], idx = -1, playing = false, token = 0, timer = null, rect = null, curEl = null;
const rateEl = $("#rate");
rateEl.value = localStorage.getItem("mscb-rate") || "1.0"; $("#rateOut").textContent = (+rateEl.value).toFixed(1) + "×";

let lastP = 0;
function movePtr(p) { lastP = p; // p: 0〜1。読み上げの進みに合わせて、対象の上を左から右へ動く
  if (!curEl) return;
  const r = curEl.getBoundingClientRect();
  const x = r.left + r.width * (0.12 + 0.76 * p), y = r.top + Math.min(r.height * 0.5, 60);
  ptr.style.transform = `translate(${Math.round(x)}px,${Math.round(y)}px)`;
}
function showCaption(c, p) {
  const n = Math.max(0, Math.min(c.text.length, Math.round(c.text.length * p)));
  capT.innerHTML = ""; const d = document.createElement("span"); d.className = "done"; d.textContent = c.text.slice(0, n);
  capT.append(d, c.text.slice(n));
  bar.style.width = ((idx + p) / list.length * 100).toFixed(1) + "%";
  movePtr(p);
}
function focusCue(c) {
  if (curEl) curEl.classList.remove("cue-on");
  curEl = c.el; if (!curEl) return;
  curEl.classList.add("cue-on");
  curEl.scrollIntoView({block: "center", behavior: reduce ? "auto" : "smooth"});
  ptr.classList.add("on");
  capW.textContent = `${c.who}（${idx + 1} / ${list.length}）`;
}
function clearTimers() { clearInterval(timer); timer = null; }
function playCue() {
  if (!playing || idx < 0 || idx >= list.length) return finish();
  const c = list[idx], my = ++token, rate = +rateEl.value;
  focusCue(c); showCaption(c, 0); clearTimers();
  stopAudio();
  const say = speakable(c.text), file = REC[say], est = Math.max(1.2, say.length / (7.5 * rate)) * 1000;
  let t0 = performance.now() + 500, ended = false, boundary = false;
  const next = () => { if (ended || my !== token) return; ended = true; clearTimers(); idx++; setTimeout(() => my === token && playCue(), 250); };
  timer = setInterval(() => { // 境界の通知が無い声でも、時間の見積もりで追尾する。通知が来たら、そちらを優先
    if (my !== token) return;
    const e = performance.now() - t0;
    if (!boundary) showCaption(c, Math.max(0, Math.min(1, e / est)));
    if (!voice && !file && e > est) next();
    if (e > est * 3 + 4000) next(); // 終了の通知が来ない場合の保険
  }, 80);
  if (file) { // 収録した音声（七海）。声の長さに合わせて字幕とポインタが進む
    setTimeout(() => {
      if (my !== token) return;
      audioEl.src = "audio/" + file; audioEl.defaultPlaybackRate = rate; audioEl.playbackRate = rate;
      audioEl.ontimeupdate = () => { if (my !== token || !(audioEl.duration > 0)) return; boundary = true; showCaption(c, Math.min(1, audioEl.currentTime / audioEl.duration)); };
      audioEl.onended = () => { if (my === token) { showCaption(c, 1); next(); } };
      audioEl.onerror = () => { if (my === token) { capW.textContent = "音声ファイルを読めませんでした"; next(); } };
      audioEl.play().catch(err => { if (my !== token) return; if (err && err.name === "NotAllowedError") { pause(); capW.textContent = "ブラウザーが音の再生を止めました。もう一度 ▶ を押してください"; } else next(); });
    }, 520);
  } else if (synth && voice) {
    setTimeout(() => {
      if (my !== token) return;
      synth.cancel();
      const u = new SpeechSynthesisUtterance(say);
      u.voice = voice; u.lang = voice.lang || "ja-JP"; u.rate = rate; u.pitch = 1.05;
      u.onstart = () => { t0 = performance.now(); };
      u.onboundary = ev => { if (my !== token || typeof ev.charIndex !== "number") return; boundary = true; showCaption(c, Math.min(1, (ev.charIndex + 1) / say.length)); };
      u.onend = () => { if (my === token) { showCaption(c, 1); next(); } };
      u.onerror = ev => { if (my === token && ev.error !== "interrupted" && ev.error !== "canceled") next(); };
      synth.speak(u);
    }, 520); // スクロールとポインタの移動を待ってから話し始める
  }
}
function finish() {
  playing = false; clearTimers(); token++; stopAudio(); if (synth) synth.cancel();
  if (curEl) curEl.classList.remove("cue-on"); ptr.classList.remove("on");
  capW.textContent = "おわり"; capT.textContent = "解説は以上です。もう一度聞くときは ▶ を押してください。タブで読者を変えられます。";
  bar.style.width = "100%"; $("#bPlay").textContent = "▶ もう一度"; idx = -1;
}
function start(from) {
  if (playing) stop();
  list = script().filter(c => c.el); idx = from || 0; playing = true;
  $("#bPlay").textContent = "⏸ 一時停止"; playCue();
}
function stop() {
  playing = false; token++; clearTimers(); stopAudio(); if (synth) synth.cancel();
  if (curEl) curEl.classList.remove("cue-on"); ptr.classList.remove("on"); curEl = null;
  $("#bPlay").textContent = "▶ 解説を聞く";
}
function pause() { playing = false; token++; clearTimers(); stopAudio(); if (synth) synth.cancel(); $("#bPlay").textContent = "▶ つづきから"; }
function resume() { playing = true; $("#bPlay").textContent = "⏸ 一時停止"; playCue(); }
function jump(d) { if (!list.length || idx < 0) return; token++; stopAudio(); if (synth) synth.cancel(); idx = Math.max(0, Math.min(list.length - 1, idx + d)); if (playing) playCue(); else { focusCue(list[idx]); showCaption(list[idx], 0); } }
$("#bPlay").onclick = () => { if (playing) pause(); else if (list.length && idx >= 0) resume(); else start(0); };
$("#bStop").onclick = () => { stop(); idx = -1; list = []; capW.textContent = "止めました"; capT.textContent = "▶ を押すと、最初から解説します。"; bar.style.width = "0"; };
$("#bPrev").onclick = () => jump(-1); $("#bNext").onclick = () => jump(1);
rateEl.onchange = rateEl.oninput = () => { $("#rateOut").textContent = (+rateEl.value).toFixed(1) + "×"; localStorage.setItem("mscb-rate", rateEl.value); };
rateEl.onchange = () => { $("#rateOut").textContent = (+rateEl.value).toFixed(1) + "×"; localStorage.setItem("mscb-rate", rateEl.value); if (playing) playCue(); }; // 速さを変えたら、いまの文を新しい速さで話し直す
addEventListener("scroll", () => { if (playing && curEl) movePtr(lastP); }, {passive: true});
addEventListener("resize", () => { if (playing && curEl) movePtr(lastP); });
addEventListener("pagehide", () => { stopAudio(); if (synth) synth.cancel(); });
/* 収録用: 全読者の読み上げ文を重複なく書き出す（tools/gen_audio.py の入力。コンソールで copy(dumpScript())） */
window.dumpScript = () => { const k = cur, out = new Set(); ORDER.forEach(a => { cur = a; renderAud(); script().forEach(c => out.add(speakable(c.text))); }); cur = k; renderAud(); return JSON.stringify([...out], null, 1); };
