"use client";
import { useEffect, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import type { DictationGrade, ListeningLesson } from "@/lib/studio-schemas";

type Wave = {
  isPlaying: () => boolean; play: () => Promise<void>; pause: () => void; seekTo: (seconds: number, scroll?: boolean) => void;
  setPlaybackRate: (speed: number, preservePitch?: boolean) => void; getCurrentTime: () => number; getDuration: () => number;
  getDecodedData: () => { getChannelData: (channel: number) => Float32Array } | null; destroy: () => Promise<void>;
  on: (name: string, callback: (...args: any[]) => void) => void; registerPlugin: (plugin: unknown) => any;
  options: { plugins: any[] };
};
type Engine = { wave: Wave; regions: any; spectrogram: any };
type Config = { lesson: ListeningLesson; selectedId: string; onSelect: (id: string) => void; onStatus: (status: "loading" | "ready" | "unavailable") => void;
  speed: number; onSpeed: (speed: number) => void; loop: boolean; onLoop: (loop: boolean) => void; onGraded: (result: DictationGrade) => void };

/** Lazy WaveSurfer v8 adapter: Regions, Timeline, windowed Spectrogram; stream URL only. */
export function LessonPlayer({ lesson, selectedId, onSelect, onStatus, speed, onSpeed, loop, onLoop, onGraded }: Config) {
  const t = useTranslations();
  const hostRef = useRef<HTMLDivElement>(null);
  const spectrogramRef = useRef<any>(null);
  const [init, setInit] = useState<{ wave: Wave; segments: ListeningLesson["segments"] } | null>(null);
  const [ready, setReady] = useState(false);
  const playingRef = useRef(false);
  useEffect(() => () => { playingRef.current = false; }, []);
  const [failed, setFailed] = useState(false);
  const [current, setCurrent] = useState(0);
  const [duration, setDuration] = useState(0);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let live = true;
    let engine: Engine | null = null;
    let disposeRegions: (() => void) | null = null;
    void Promise.all([import("wavesurfer.js"), import("wavesurfer.js/plugins/regions"), import("wavesurfer.js/plugins/timeline"), import("wavesurfer.js/plugins/spectrogram"), import("@/lib/studio-api")])
      .then(async ([WaveSurfer, Regions, Timeline, Spectrogram]) => {
        if (!live) return;
        const wave = WaveSurfer.default.create({ url: lesson.audio_url, container: host, height: 91,
          waveColor: "#b9c9b5", progressColor: "#307a59", cursorColor: "#224d3f", cursorWidth: 2,
          barWidth: 2, barRadius: 3, barGap: 2, dragToSeek: true, backend: "WebAudio", plugins: [
            Regions.default.create(), Timeline.default.create({ height: 18 }),
            Spectrogram.default.create({ labels: true, rendering: "windowed" }),
          ],
        }) as unknown as Wave;
        const regions = wave.options.plugins[0];
        spectrogramRef.current = wave.options.plugins[2];
        engine = { wave, regions, spectrogram: spectrogramRef.current };
        wave.on("error", () => { if (live) { setFailed(true); onStatus("unavailable"); } });
        wave.on("ready", () => {
          if (!live) return;
          regions.clearRegions();
          for (const part of lesson.segments) regions.addRegion({ id: part.id, start: part.start_ms / 1000,
            end: part.end_ms / 1000, drag: true, resize: true, color: part.id === selectedId ? "rgba(217, 152, 59, .26)" : "rgba(74, 133, 91, .15)" });
          engine = { wave, regions, spectrogram: spectrogramRef.current };
          setInit({ wave, segments: lesson.segments });
        });
        wave.on("timeupdate", (value: number) => { if (live) setCurrent(value); });
        wave.on("ready", () => { if (live) setDuration(wave.getDuration()); });
        wave.on("finish", () => { if (live) { playingRef.current = false; setCurrent(0); } });
        regions.on("region-clicked", (region: { id?: string }, event: Event) => { event.stopPropagation(); if (region.id) onSelect(region.id); });
        const disposeLoop = regions.on("region-out", (region: { id?: string }) => { if (live && loop && region.id === selectedId) void wave.play(); });
        disposeRegions = typeof disposeLoop === "function" ? disposeLoop : null;
        wave.setPlaybackRate(speed, true);
      }).catch(() => { if (live) { setFailed(true); onStatus("unavailable"); } });
    return () => { live = false; disposeRegions?.(); if (engine) void engine.wave.destroy(); };
  // Each stream URL owns exactly one engine, with events disposed on replacement.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lesson.audio_url]);

  useEffect(() => {
    if (!init) return;
    init.wave.setPlaybackRate(speed, true);
    const regions = init.wave.options.plugins[0];
    regions.loop = false;
    for (const region of regions.getRegions()) region.setOptions({ color: region.id === selectedId ? "rgba(217, 152, 59, .27)" : "rgba(74, 133, 91, .14)" });
    spectrogramRef.current?.setOptions({ rendering: "windowed" });
    setDuration(init.wave.getDuration());
    setReady(true); onStatus("ready");
  }, [init, loop, selectedId, speed]); // The event and plugin objects are owned by this stream's engine.

  async function toggle() {
    const wave = init?.wave;
    if (!wave) return;
    if (wave.isPlaying()) { wave.pause(); playingRef.current = false; return; }
    try { await wave.play(); playingRef.current = true; } catch { setFailed(true); onStatus("unavailable"); }
  }
  function seekBy(delta: number) { const wave = init?.wave; if (!wave) return; wave.seekTo(Math.max(0, Math.min(wave.getDuration(), wave.getCurrentTime() + delta)), true); }
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target?.matches("textarea, input, select, [contenteditable='true']")) return;
      if (event.key === "Tab") { event.preventDefault(); onLoop(!loop); }
      else if (event.key === " ") { event.preventDefault(); void toggle(); }
      else if (event.ctrlKey && event.key === "ArrowLeft") { event.preventDefault(); seekBy(-2); }
      else if (event.ctrlKey && event.key === "ArrowRight") { event.preventDefault(); seekBy(2); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });
  useEffect(() => {
    if (init && !init.wave.isPlaying()) {
      const segment = init.segments.find((item) => item.id === selectedId);
      init.wave.seekTo(segment ? segment.start_ms / 1000 : 0, true);
    }
  }, [init, selectedId]);
  if (failed) return <div className="player-fallback" role="status"><strong>{t("audioUnavailable")}</strong><span>{t("audioMissingCopy")}</span></div>;
  return <div className="learn-player">
    <div ref={hostRef} className="wave-host" aria-label={t("playbackWave")} />
    {!ready && <div className="player-fallback" role="status"><strong>{t("lessonPlaybackNote")}</strong></div>}
    <div className="learn-player-controls">
      <button type="button" className="play-button" onClick={() => void toggle()} disabled={!ready || !Number.isFinite(duration)} aria-label={playingRef.current || init?.wave.isPlaying() ? "Pause" : "Play"}>{playingRef.current || init?.wave.isPlaying() ? "Ⅱ" : "▶"}</button>
      <span className="player-time ui-numeric">{formatTime(current)} / {formatTime(duration)}</span>
      <button type="button" className="player-loop" aria-pressed={loop} onClick={() => onLoop(!loop)} disabled={!ready}>↻ {t("playbackLoop")}</button>
      <input className="player-timeline" aria-label={t("playbackTimeline")} type="range" min={0} max={Math.max(1, duration)} step={0.1} value={Math.min(current, duration || 1)} disabled={!ready} onChange={(event) => init?.wave.seekTo(Number(event.target.value), true)} />
      <select className="player-speed" aria-label={t("playbackSpeed")} value={speed} onChange={(event) => onSpeed(Number(event.target.value))}>{[0.5, 0.75, 1, 1.25, 1.5].map((value) => <option value={value} key={value}>{value}x</option>)}</select>
    </div>
  </div>;
}
function formatTime(value: number) { if (!Number.isFinite(value)) return "0:00"; return `${Math.floor(value / 60)}:${Math.floor(value % 60).toString().padStart(2, "0")}`; }
