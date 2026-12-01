// Web: the mic of the karaoke page (Karaoke.js openMic / measureSpeakerDelay / MediaRecorder), outside React. The
// recording uses the raw stream; what you hear goes mic → boost (auto level) → compressor → gate → dry + echo →
// limiter → headphones. The mic works only on a secure page (127.0.0.1 or https).
import { extOf } from './beat';
import {
  autoGain, beepDelays, createHowlDetector, ECHO_FEEDBACK, ECHO_S, GATE_CLOSED, gateOpen, levelOf, meterPct, micText, monitorGains,
  noiseFloor, type Mix,
} from './karaoke';

export { extOf };

const MIMES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus', 'audio/ogg'];

export const canRecord = (): boolean => {
  const w = globalThis as unknown as { isSecureContext?: boolean; navigator?: Navigator; MediaRecorder?: unknown };
  return !!(w.isSecureContext && w.navigator?.mediaDevices?.getUserMedia && w.MediaRecorder);
};

export interface MicEvents {
  /** 0…100, every frame */
  level: (pct: number) => void;
  /** the mic line (level / boost / room noise), every 200 ms */
  text: (s: string) => void;
  /** a howl was heard while the monitor was on */
  howl: () => void;
}

export interface Mic {
  out: Mix['out'];
  /** browser-reported latency (s): base + output */
  latency: () => number;
  apply: (mix: Mix) => void;
  measure: () => Promise<number | null>;
  record: () => Recording;
  close: () => void;
}

export interface Recording {
  mime: string;
  /** stop: the take as a File (null when cancelled) */
  stop: (send: boolean) => Promise<File | null>;
}

export async function openMic(mix: Mix, on: MicEvents): Promise<Mic> {
  // speakers: the browser's echo cancelling keeps the music out of the recording (else the beat is scored as you)
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: mix.out === 'speakers', noiseSuppression: false, autoGainControl: false } });
  let cur = mix;
  let raf = 0;
  let auto: ReturnType<typeof setInterval> | 0 = 0;
  let audio: AudioContext | null = null;
  let graph: { src: MediaStreamAudioSourceNode; dry: GainNode; wet: GainNode; boost: GainNode } | null = null;
  try {
    audio = new AudioContext({ latencyHint: 'interactive' });
    await audio.resume?.();
    const ctx = audio;
    const src = ctx.createMediaStreamSource(stream);
    const an = ctx.createAnalyser();
    an.fftSize = 1024;
    src.connect(an);
    const boost = ctx.createGain();
    const gate = ctx.createGain();
    gate.gain.value = GATE_CLOSED;
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -26; comp.knee.value = 12; comp.ratio.value = 4; comp.attack.value = 0.003; comp.release.value = 0.2;
    const limit = ctx.createDynamicsCompressor();         // never clips, whatever the sliders say
    limit.threshold.value = -3; limit.knee.value = 0; limit.ratio.value = 20; limit.attack.value = 0.001; limit.release.value = 0.1;
    const dry = ctx.createGain();
    const wet = ctx.createGain();
    const delay = ctx.createDelay(1);
    const fb = ctx.createGain();
    delay.delayTime.value = ECHO_S;
    fb.gain.value = ECHO_FEEDBACK;
    const g = monitorGains(cur);
    dry.gain.value = g.dry;
    wet.gain.value = g.wet;
    src.connect(boost).connect(comp).connect(gate);
    gate.connect(dry).connect(limit);
    gate.connect(delay);
    delay.connect(fb).connect(delay);
    delay.connect(wet).connect(limit);
    limit.connect(ctx.destination);
    graph = { src, dry, wet, boost };
    // auto level: every 200 ms, from the last ~6 s of the raw mic (room noise = its quiet part)
    const recent: number[] = [];
    let floor = 0;
    const raw = new Float32Array(an.fftSize);
    auto = setInterval(() => {
      an.getFloatTimeDomainData(raw);
      let e = 0;
      for (const x of raw) e += x * x;
      recent.push(Math.sqrt(e / raw.length));
      if (recent.length > 30) recent.shift();
      floor = noiseFloor(recent);
      const level = levelOf(recent, floor);
      const b = cur.auto ? autoGain(level, floor) : 1;
      if (level || !cur.auto) boost.gain.setTargetAtTime(b, ctx.currentTime, 0.5);   // auto off: back to ×1
      on.text(micText(level, cur.auto ? b : 1, floor));
    }, 200);
    const howl = createHowlDetector();
    const spec = new Float32Array(an.frequencyBinCount);
    const buf = new Float32Array(an.fftSize);
    let openUntil = 0;
    let gateOn = false;
    const draw = () => {
      an.getFloatTimeDomainData(buf);
      let s = 0;
      for (const x of buf) s += x * x;
      const rms = Math.sqrt(s / buf.length);
      // gate: opens at once when you sing, closes 0.3 s after you stop (no chopped word ends)
      const now = performance.now();
      if (gateOpen(rms, floor)) openUntil = now + 300;
      const open = now < openUntil;
      if (open !== gateOn) {
        gateOn = open;
        gate.gain.setTargetAtTime(open ? 1 : GATE_CLOSED, ctx.currentTime, open ? 0.005 : 0.08);
      }
      an.getFloatFrequencyData(spec);
      if (monitorGains(cur).dry > 0 && howl(spec, now)) on.howl();
      on.level(meterPct(rms, boost.gain.value));
      raf = requestAnimationFrame(draw);
    };
    raf = requestAnimationFrame(draw);
  } catch { /* no Web Audio: recording still works, without monitor / meter */ }

  return {
    out: mix.out,
    latency: () => (audio ? ((audio as AudioContext & { outputLatency?: number }).baseLatency || 0) + ((audio as AudioContext & { outputLatency?: number }).outputLatency || 0) : 0),
    apply(m) {
      cur = m;
      if (!graph || !audio) return;
      const g = monitorGains(m);
      graph.dry.gain.setTargetAtTime(g.dry, audio.currentTime, 0.02);   // smooth: no click when a slider moves
      graph.wet.gain.setTargetAtTime(g.wet, audio.currentTime, 0.02);
    },
    measure: () => (audio && graph ? measureSpeakerDelay(audio, graph.src) : Promise.resolve(null)),
    record() {
      const mime = MIMES.find((x) => MediaRecorder.isTypeSupported?.(x)) ?? '';
      const recorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
      const chunks: Blob[] = [];
      recorder.ondataavailable = (e) => { if (e.data?.size) chunks.push(e.data); };
      recorder.start(1000);
      const type = recorder.mimeType || mime;
      return {
        mime: type,
        stop: (send) => new Promise((resolve) => {
          recorder.onstop = () => {
            if (!send) { resolve(null); return; }
            const blob = new Blob(chunks, { type: type || 'audio/webm' });
            resolve(new File([blob], `take.${extOf(type)}`, { type: blob.type }));
          };
          try { recorder.stop(); } catch { resolve(null); }
        }),
      };
    },
    close() {
      cancelAnimationFrame(raf);
      if (auto) clearInterval(auto);
      stream.getTracks().forEach((t) => t.stop());
      void audio?.close().catch(() => {});
      on.level(0);
    },
  };
}

/** play 3 short beeps on the speakers, listen with the mic (same AudioContext clock) → round trip in s, or null */
async function measureSpeakerDelay(audio: AudioContext, src: MediaStreamAudioSourceNode): Promise<number | null> {
  const proc = audio.createScriptProcessor(1024, 1, 1);
  const mute = audio.createGain();
  mute.gain.value = 0;
  const chunks: { t: number; x: Float32Array }[] = [];
  proc.onaudioprocess = (e) => {
    const x = e.inputBuffer.getChannelData(0);
    chunks.push({ t: audio.currentTime - x.length / audio.sampleRate, x: Float32Array.from(x) });
  };
  src.connect(proc);
  proc.connect(mute).connect(audio.destination);
  const t0 = audio.currentTime + 0.4;
  const scheduled = [t0, t0 + 0.6, t0 + 1.2];
  for (const t of scheduled) {
    const o = audio.createOscillator();
    const g = audio.createGain();
    o.frequency.value = 2500;
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(0.8, t + 0.002);
    g.gain.setValueAtTime(0.8, t + 0.03);
    g.gain.linearRampToValueAtTime(0, t + 0.035);
    o.connect(g).connect(audio.destination);
    o.start(t);
    o.stop(t + 0.05);
  }
  await new Promise((r) => setTimeout(r, 2600));
  src.disconnect(proc);
  proc.disconnect();
  const before = chunks.filter((c) => c.t < t0 - 0.05).flatMap((c) => Array.from(c.x, Math.abs));
  const noise = before.length ? before.sort((a, b) => a - b)[Math.floor(before.length * 0.95)]! : 0.01;
  const thr = Math.max(0.02, noise * 4);
  const heardAt = scheduled.map((t) => {
    for (const c of chunks) {
      if (c.t + c.x.length / audio.sampleRate < t) continue;
      for (let i = 0; i < c.x.length; i += 1) {
        const at = c.t + i / audio.sampleRate;
        if (at >= t && at < t + 0.55 && Math.abs(c.x[i]!) > thr) return at;
      }
    }
    return null;
  });
  return beepDelays(scheduled, heardAt);
}
