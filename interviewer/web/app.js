"use strict";

const $ = id => document.getElementById(id);
const views = ["setup", "practice", "feedback", "report", "past", "jobs"];
let current, timer, camera, microphone, revision = 0;
const video = document.querySelector("video");

function el(tag, text, klass) {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  if (klass) element.className = klass;
  return element;
}

function error(message = "") {
  $("error").textContent = message;
  $("error").hidden = !message;
  if (message) $("error").scrollIntoView({block: "nearest"});
}

async function api(path, data, method = data ? "POST" : "GET") {
  const opts = {method};
  if (data instanceof FormData) opts.body = data;
  else if (data) {
    opts.headers = {"Content-Type": "application/json"};
    opts.body = JSON.stringify(data);
  }
  const response = await fetch("/api/" + path, opts);
  if (response.status === 204) return;
  const result = await response.json();
  if (!response.ok) {
    throw new Error(typeof result.detail === "string" ? result.detail : "Check your input and try again.");
  }
  return result;
}

async function upload(path, file) {
  const data = new FormData();
  data.append("file", file);
  return api(path, data);
}

function show(page) {
  stopMic();
  stopCamera();
  clearInterval(timer);
  revision++;
  error();
  views.forEach(v => { $(v).hidden = v !== page; });
  $("opportunities").removeAttribute("aria-current");
  $("studio").removeAttribute("aria-current");
  $("history").removeAttribute("aria-current");
  $(page === "jobs" ? "opportunities" : page === "past" ? "history" : "studio").setAttribute("aria-current", "page");
  const heading = $(page).querySelector("h1");
  heading.tabIndex = -1;
  heading.focus({preventScroll:true});
  window.scrollTo(0, 0);
}

function preview() {
  const data = new FormData($("config"));
  const count = Number(data.get("count"));
  $("preview").textContent = data.get("role");
  $("duration").textContent = data.get("category") + " · " + count +
      (count === 1 ? " question" : " questions") + " · ~" + count * 2 + " min";
  $("upload-status").textContent = data.get("category") === "Technical"
    ? "Import skills from a PDF or TXT file up to 2 MB."
    : "Skills personalize technical sessions only.";
}

function drawWave() {
  const ns = "http://www.w3.org/2000/svg";
  for (let i = 0; i < 34; i++) {
    const line = document.createElementNS(ns, "path");
    let path = "";
    for (let x = -4; x <= 484; x += 2) {
      const t = i / 33;
      const amplitude = 14 + 37 * Math.exp(-(((x - 320) / 145) ** 2));
      const y = 94 + (t - .5) * 42 + amplitude * Math.sin(x * .019 - 1.5 + t * 3.45)
        + 7 * Math.cos(x * .032 + t * 5);
      path += (path ? "L" : "M") + x + " " + y.toFixed(2);
    }
    line.setAttribute("d", path);
    line.setAttribute("stroke", i < 17 ? "#DBFFA3" : "#86DEB1");
    line.setAttribute("stroke-opacity", String(.9 - i / 60));
    line.setAttribute("fill", "none");
    $("wave").append(line);
  }
}

$("config").onchange = e => { if (e.target !== $("upload")) preview(); };
$("pick").onclick = () => $("upload").click();
$("upload").onchange = async () => {
  const file = $("upload").files[0];
  if (!file) return;
  if (file.size > 2000000) {
    $("upload").value = "";
    return error("Choose a résumé up to 2 MB.");
  }
  const epoch = revision;
  error();
  $("pick").disabled = $("start").disabled = true;
  try {
    const {skills} = await upload("resume", file);
    if (epoch !== revision) return;
    $("skills").value = skills.join(", ");
    $("upload-status").textContent = skills.length
      ? "Matched " + skills.length + " skills. Edit them to set your focus."
      : "No known skills found. Add your skills or use the role default.";
  } catch (e) { if (epoch === revision) error(e.message); }
  finally {
    $("upload").value = "";
    $("pick").disabled = $("start").disabled = false;
  }
};

async function action(button, work, waiting) {
  const old = Array.from(button.childNodes);
  const epoch = revision;
  button.disabled = true;
  button.textContent = waiting;
  error();
  try {
    const result = await work();
    if (epoch === revision) return result;
  } catch (e) {
    if (epoch === revision) error(e.message);
  } finally {
    button.disabled = false;
    button.replaceChildren(...old);
  }
}

$("config").onsubmit = async e => {
  e.preventDefault();
  const session = await action($("start"), () =>
    api("sessions", Object.fromEntries(new FormData($("config")))), "Preparing questions…");
  if (!session) return;
  $("skills").value = "";
  current = session;
  next();
  refresh();
};

function next() {
  if (current.summary) return report();
  $("area").textContent = current.role;
  show("practice");
  $("round").textContent = "Question " + (current.revision + 1) + " of " + current.count;
  $("progress").max = current.count;
  $("progress").value = current.revision;
  $("question").textContent = current.current.question;
  const cues = current.answer_cues || [];
  $("cues").replaceChildren(...cues.map(cue => el("li", cue)));
  $("scope").hidden = !cues.length;
  $("difficulty").textContent = current.category + " · " + current.difficulty + " · " + current.current.source;
  $("answer").value = "";
  $("audio").textContent = "Review your transcript before submitting.";
  const end = Date.now() + 120000;
  $("timer").textContent = "02:00";
  timer = setInterval(() => {
    const left = Math.max(0, Math.ceil((end - Date.now()) / 1000));
    $("timer").textContent = [Math.floor(left / 60), left % 60].map(n => String(n).padStart(2, "0")).join(":");
    if (!left) clearInterval(timer);
  }, 500);
}

function review(container, turn) {
  const items = [
    el("span", turn.topic + " · " + turn.difficulty + " · " + turn.score + "% coverage", "eyebrow"),
    el("h2", turn.question),
    el("h3", "Your answer"),
    el("p", turn.answer),
  ];
  for (const [label, concepts] of [["Matched concepts", turn.covered], ["To revisit", turn.missed]]) {
    if (!concepts.length) continue;
    const section = el("div");
    const list = el("ul");
    for (const c of concepts) list.append(el("li", c));
    section.append(el("h3", label), list);
    items.push(section);
  }
  items.push(el("p", turn.tip, "tip"), el("small", "Guide " + turn.id + " · " + turn.source +
    " · Coverage measures similarity to the rubric. Check factual accuracy separately."));
  if (turn.reading) {
    const reference = el("a", "Read more on " + new URL(turn.reading).hostname + " ↗");
    reference.href = turn.reading;
    reference.rel = "noreferrer";
    reference.target = "_blank";
    items.push(reference);
  }
  container.replaceChildren(...items);
}

$("submission").onsubmit = async e => {
  e.preventDefault();
  const answer = $("answer").value.trim();
  if (!answer) return error("Write an answer to continue.");
  if (microphone || $("record").disabled) return;
  $("record").disabled = true;
  const session = await action($("submit"), () =>
    api("sessions/" + current.id + "/answer", {answer, revision: current.revision}), "Checking answer…");
  $("record").disabled = false;
  if (!session) return;
  current = session;
  show("feedback");
  $("result-label").textContent = "Question " + current.revision + " of " + current.count;
  review($("review"), current.turns.at(-1));
  $("continue").textContent = current.summary ? "View report →" : "Next question · " + current.difficulty + " →";
  refresh();
};
$("continue").onclick = next;

function report() {
  show("report");
  const summary = current.summary;
  $("download").href = "/api/sessions/" + current.id + "/report.pdf";
  const overview = el("div");
  overview.append(el("h3", summary.covered + " of " + summary.total + " guide concepts matched"),
    el("p", summary.review.length ? "Revisit " + summary.review.join(", ") + "." :
      "You covered all the guide criteria. Try a harder session."));
  $("summary").replaceChildren(el("span", summary.average + "%", "metric"), overview);
  $("breakdown").replaceChildren();
  current.turns.forEach((turn, index) => {
    const detail = el("details", null, "panel");
    const title = el("summary", (index + 1) + ". " + turn.topic);
    title.append(el("span", turn.score + "%"));
    const body = el("div", null, "review");
    review(body, turn);
    detail.append(title, body);
    $("breakdown").append(detail);
  });
}

async function openSession(id, button) {
  const data = await action(button, () => api("sessions/" + id), "Opening…");
  if (data) {
    current = data;
    next();
  }
}

async function refresh() {
  try {
    const sessions = await api("sessions");
    $("total").textContent = sessions.length || "";
    const latest = sessions.find(s => !s.summary);
    $("resume-last").hidden = !latest;
    $("resume-last").onclick = latest ? () => openSession(latest.id, $("resume-last")) : null;
    const host = $("sessions");
    host.replaceChildren();
    if (!sessions.length) {
      const empty = el("div", null, "empty panel");
      empty.append(el("h3", "No sessions yet"), el("p", "Start an interview to save your progress here."));
      host.append(empty);
    }
    for (const item of sessions) {
      const card = el("article", null, "panel session");
      const desc = el("div");
      desc.append(el("h3", item.role + " · " + item.category),
        el("p", new Date(item.created).toLocaleString() + " · " + (item.summary
          ? item.summary.average + "% coverage" : item.revision + " of " + item.count + " answered")));
      const open = el("button", item.summary ? "View report" : "Resume");
      open.onclick = () => openSession(item.id, open);
      const remove = el("button", "Delete", "remove");
      remove.onclick = async () => {
        if (!confirm("Permanently delete this interview and its answers?")) return;
        try {
          await api("sessions/" + item.id, null, "DELETE");
          if (current?.id === item.id) {
            current = null;
            $("answer").value = "";
            $("download").removeAttribute("href");
            for (const section of ["review", "summary", "breakdown", "question", "cues"]) {
              $(section).replaceChildren();
            }
          }
          await refresh();
        } catch (e) { error(e.message); }
      };
      card.append(desc, open, remove);
      host.append(card);
    }
  } catch (e) { error(e.message); }
}

function stopStream(stream) {
  stream?.getTracks().forEach(track => track.stop());
}

function stopCamera() {
  stopStream(camera);
  camera = video.srcObject = null;
  video.hidden = true;
  $("placeholder").hidden = false;
  $("camera").textContent = "Enable camera";
  $("tips").textContent = "Get live framing and lighting tips. Frames are discarded after analysis.";
}

async function checkFrame(stream) {
  if (camera !== stream) return;
  try {
    if (video.videoWidth) {
      const canvas = document.createElement("canvas");
      canvas.width = 512;
      canvas.height = Math.round(512 * video.videoHeight / video.videoWidth);
      canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
      const image = await new Promise(done => canvas.toBlob(done, "image/jpeg", .8));
      if (camera !== stream) return;
      const result = await upload("frame", image);
      if (camera === stream) $("tips").textContent = result.detector + " · " + result.tips.join(" ");
    }
    if (camera === stream) setTimeout(() => checkFrame(stream), 2300);
  } catch (e) {
    if (camera === stream) {
      stopCamera();
      $("tips").textContent = e.message;
    }
  }
}

$("camera").onclick = async () => {
  if (camera) return stopCamera();
  const epoch = revision;
  $("camera").disabled = true;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({video:true});
    if (revision !== epoch) return stopStream(stream);
    camera = video.srcObject = stream;
    stream.getVideoTracks()[0].onended = () => {
      if (camera !== stream) return;
      stopCamera();
      $("tips").textContent = "Camera disconnected. Reconnect it to resume coaching.";
    };
    video.hidden = false;
    $("placeholder").hidden = true;
    $("camera").textContent = "Disable camera";
    $("tips").textContent = "Checking your framing…";
    checkFrame(stream);
  } catch {
    $("tips").textContent = "Camera access unavailable. You can continue without video.";
  } finally { $("camera").disabled = false; }
};

function wav(chunks) {
  const bytes = chunks.reduce((n, frame) => n + frame.byteLength, 0);
  const header = new ArrayBuffer(44);
  const view = new DataView(header);
  const text = (at, str) => [...str].forEach((c,i) => view.setUint8(at+i, c.charCodeAt(0)));
  text(0, "RIFF"); text(8, "WAVEfmt "); text(36, "data");
  for (const [at, value] of [[4,36+bytes],[16,16],[24,16000],[28,32000],[40,bytes]]) {
    view.setUint32(at, value, true);
  }
  for (const [at, value] of [[20,1],[22,1],[32,2],[34,16]]) view.setUint16(at, value, true);
  return new Blob([header, ...chunks], {type:"audio/wav"});
}

function stopMic() {
  if (!microphone) return;
  const {stream, context, node} = microphone;
  microphone = null;
  if (node) node.port.onmessage = null;
  stopStream(stream);
  context?.close();
  $("record").classList.remove("active");
  $("record").textContent = "Record answer";
  $("submit").disabled = false;
}

async function finishMic() {
  if (!microphone) return;
  const epoch = revision;
  const {chunks} = microphone;
  stopMic();
  $("submit").disabled = $("record").disabled = true;
  $("audio").textContent = "Transcribing locally…";
  try {
    const result = await upload("transcribe", wav(chunks));
    if (epoch !== revision) return;
    const text = ($("answer").value + " " + result.text).trim();
    $("answer").value = text.slice(0, 4000);
    $("audio").textContent = result.speech_seconds + "s of speech · " +
      (text.length > 4000 ? "Trimmed to 4,000 characters." : "Edit the transcript before submitting.");
  } catch (e) {
    if (epoch === revision) $("audio").textContent = e.message;
  } finally { $("submit").disabled = $("record").disabled = false; }
}

$("record").onclick = async () => {
  if (microphone) return finishMic();
  const epoch = revision;
  $("record").disabled = $("submit").disabled = true;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({audio:{channelCount:1, echoCancellation:true}});
    if (revision !== epoch) return stopStream(stream);
    microphone = {stream, chunks:[]};
    stream.getAudioTracks()[0].onended = () => {
      if (microphone?.stream !== stream) return;
      stopMic();
      $("audio").textContent = "Microphone disconnected. Record again or type your answer.";
    };
    const context = microphone.context = new AudioContext({sampleRate:16000});
    await context.audioWorklet.addModule("/static/capture.js");
    if (revision !== epoch || microphone?.stream !== stream) return;
    const node = microphone.node = new AudioWorkletNode(context, "capture");
    context.createMediaStreamSource(stream).connect(node);
    node.connect(context.destination);
    node.port.onmessage = ({data}) => {
      if (!microphone || epoch !== revision) return;
      const seconds = microphone.chunks.push(data) / 10;
      $("audio").textContent = "Recording · " + Math.floor(seconds) + "s / 120s";
      if (seconds >= 120) finishMic();
    };
    $("record").classList.add("active");
    $("record").textContent = "Stop and transcribe";
    await context.resume();
  } catch {
    if (epoch === revision) {
      stopMic();
      $("audio").textContent = "Microphone unavailable. Allow access on localhost or type your answer.";
    }
  } finally {
    $("record").disabled = false;
    if (!microphone) $("submit").disabled = false;
  }
};

$("history").onclick = () => { show("past"); refresh(); };
$("studio").onclick = $("restart").onclick = $("another").onclick = () => { show("setup"); refresh(); };
window.addEventListener("pagehide", () => { stopMic(); stopCamera(); });
drawWave();
preview();
refresh();


// Use only the editable profile or saved skill names, never conversation text.
for (const option of $("role").options) $("job-role").add(option.cloneNode(true));
function openJobs(fromReport) {
  $("job-role").value = fromReport ? current.role : $("role").value;
  $("job-skills").value = fromReport ? current.skills.join(", ") : $("skills").value;
  show("jobs");
  $("job-form").requestSubmit();
}
$("opportunities").onclick = () => openJobs(!$("report").hidden);
$("report-jobs").onclick = () => openJobs(true);
$("edit-profile").onclick = () => $("studio").click();

function listing(job) {
  const card = el("article", null, "panel vacancy");
  const heading = el("h3");
  const link = el("a", job.title);
  link.href = job.url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  heading.append(link);
  const reasons = el("div", null, "job-tags");
  if (job.role_match) reasons.append(el("span", "Role match", "direct"));
  for (const name of job.matched_skills) reasons.append(el("span", name));
  card.append(el("p", job.company + " · " + job.location), heading, reasons);
  return card;
}

let jobRequest = 0;
$("job-form").onsubmit = async event => {
  event.preventDefault();
  const id = ++jobRequest, epoch = revision;
  const active = () => id === jobRequest && epoch === revision;
  const query = {
    role: $("job-role").value, skills: $("job-skills").value,
    location: $("job-location").value, internships: $("job-intern").checked
  };
  const status = $("job-status"), list = $("matches");
  status.textContent = "Checking openings…";
  list.replaceChildren();
  error();
  try {
    for (let attempt = 0; active(); attempt++) {
      const data = await api("jobs", query);
      if (!active()) return;
      if (data.disabled) {
        status.textContent = "Job boards are disabled on this server.";
        return;
      }
      if (!data.sources) {
        status.textContent = "Fetching openings from employer job boards…";
        if (attempt >= 30) {
          status.textContent = "Still updating. Select Find matches again shortly.";
          return;
        }
        await new Promise(resolve => setTimeout(resolve, 1500));
        continue;
      }
      const times = data.sources.filter(s => s.synced).map(s => s.synced);
      const failed = data.sources.filter(s => s.failed).map(s => s.name);
      const updated = times.length ? new Date(Math.min(...times)*1000).toLocaleString() : "";
      status.replaceChildren(el("h2", data.jobs.length === 1 ? "1 match" : data.jobs.length + " matches"),
        el("small", data.total + " jobs indexed" + (updated ? " · Last sync " + updated : "") +
          (data.refreshing ? " · Updating…" : "")));
      if (failed.length) status.append(el("small", "Update failed for " +
        failed.join(", ") + ". Cached openings expire after 48 hours."));
      if (!data.jobs.length) {
        list.append(el("p", data.total ? "Try a different location or include full-time roles."
          : "No current openings are available. Please check back later.", "panel empty"));
      } else {
        list.append(...data.jobs.map(listing));
        list.append(el("small", "Showing up to 12 matches. Check qualifications and availability on the employer’s site."));
      }
      return;
    }
  } catch (e) {
    if (active()) status.textContent = e.message;
  }
};
