import React, { useState, useEffect } from "react";
import {
  ChevronRight,
  FolderOpen,
  Heart,
  Star,
  RefreshCw,
  Users,
  X,
  Square,
  Play,
  Plus,
  Check,
  Trash2,
  Pencil,
  UserRound,
} from "lucide-react";
import "./collections.css";

export function Folders({ d, send, picture, back }) {
  return (
    <article className="media collections">
      <header>
        <h1>
          <Star />
          收藏夹
        </h1>
        <em />
        <div className="switch">
          <button onClick={back}>
            <Heart />
            收藏视频
          </button>
          <button className="danger">
            <FolderOpen />
            收藏夹
          </button>
        </div>
      </header>
      <header>
        <FolderOpen /> 共 {d.cards?.length || 0} 个收藏夹
        <em />
        <button onClick={() => send("refresh")}>
          <RefreshCw />
          刷新
        </button>
      </header>
      <div className="albums">
        {d.cards?.map((f, n) => (
          <button
            className="album"
            key={n}
            onClick={() => {
              send("group", n);
              back();
            }}
          >
            <div className="albumArt">
              <FolderOpen />
              {picture(f.cover) && (
                <img
                  loading="lazy"
                  src={picture(f.cover)}
                  onError={(e) => (e.currentTarget.hidden = true)}
                />
              )}
            </div>
            <div>
              <FolderOpen />
              <div>
                <b>{f.name}</b>
                <small>{f.count ?? "—"} 个作品</small>
              </div>
              <ChevronRight />
            </div>
          </button>
        ))}
      </div>
      {!d.cards?.length && <p>{d.message || "暂无收藏夹"}</p>}
    </article>
  );
}

const when = (t) =>
  t
    ? new Date(t * 1000).toLocaleString("zh-CN", {
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      })
    : "—";
function Quality({ value, set }) {
  return (
    <select value={value} onChange={(e) => set(e.target.value)}>
      {["4K", "1080p", "720p", "仅音频"].map((q) => (
        <option key={q}>{q}</option>
      ))}
    </select>
  );
}
function Author({ r, d, send, picture }) {
  const [name, on, checked, error, auto, interval, id, face, q, last, bv] = r;
  const [editing, E] = useState(false),
    [remove, R] = useState(false),
    [quality, Q] = useState(q);
  const act = (command, ...params) => send("rule", [id, command, ...params]);
  return (
    <section className="authorRow">
      <div className="row">
        <button
          className="portrait"
          title="打开主页"
          onClick={() => send("space", id)}
        >
          {picture(face) ? <img src={picture(face)} /> : <UserRound />}
        </button>
        <div className="identity">
          <b>{name}</b>{" "}
          <mark>{d.busy.includes(id) ? "检测中" : on ? "启用" : "暂停"}</mark>
          <small>
            UID {id}　{interval} 分钟 · {auto ? q : "仅通知"}
          </small>
          <small>
            上次 {when(checked)}　新作品 {when(last)}　{bv}
          </small>
          {error && <small className="fault">{error}</small>}
        </div>
        <button
          className="ghost"
          title="立即检测"
          disabled={!!d.cooldown || d.busy.includes(id)}
          onClick={() => act("check")}
        >
          <RefreshCw />
        </button>
        <button className="ghost" title="编辑" onClick={() => E(!editing)}>
          <Pencil />
        </button>
        <button className="ghost" onClick={() => act("toggle", !on)}>
          {on ? "暂停" : "启用"}
        </button>
        <button className="danger" title="取消监控" onClick={() => R(!remove)}>
          <Trash2 />
        </button>
      </div>
      {remove && (
        <div className="row">
          确认取消监控？<button onClick={() => R(false)}>保留</button>
          <button className="danger" onClick={() => act("remove")}>
            确认移除
          </button>
        </div>
      )}
      {editing && (
        <form
          className="row"
          onSubmit={(e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            act("save", +f.get("interval"), quality, f.has("auto"), on);
            E(false);
          }}
        >
          <input
            type="number"
            required
            name="interval"
            min="5"
            max="60"
            defaultValue={interval}
          />{" "}
          分钟
          <Quality value={quality} set={Q} />
          <label>
            <input type="checkbox" name="auto" defaultChecked={!!auto} />{" "}
            自动下载
          </label>
          <button className="pink">
            <Check />
            保存
          </button>
        </form>
      )}
    </section>
  );
}
export function Authors({ d, send, picture, close }) {
  const [minutes, M] = useState(d.interval),
    [gap, G] = useState(d.gap),
    [quality, Q] = useState(d.authorQuality),
    [auto, A] = useState(d.authorAuto),
    [saved, S] = useState(false);
  const rules = d.rules,
    enabled = rules.filter((r) => r[1]).length;
  useEffect(() => {
    const key = (e) => {
      if (e.key === "Escape") close();
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [close]);
  return (
    <div className="curtain" onClick={close}>
      <div
        role="dialog"
        aria-label="作者监控"
        className="authors"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="row cap">
          <div>
            <h1>
              <Users />
              作者监控
            </h1>
            <small>
              管理监控作者和轮询参数。每位作者可单独调整检测间隔和画质。
            </small>
          </div>
          <em />
          <button className="ghost" onClick={close}>
            <X />
          </button>
        </div>
        <div className="scrollBody">
          <div className="row statusBox">
            <div>
              <b>
                {d.paused
                  ? "作者监控已暂停"
                  : d.cooldown
                    ? "监控冷却中"
                    : enabled
                      ? "作者监控已启用"
                      : "尚未启用作者"}
              </b>
              <small>
                {d.cooldown
                  ? "B站限制请求，预计 " + when(d.cooldown) + " 恢复检测"
                  : d.activity[0]?.[1] || "上次检测 " + when(rules[0]?.[2])}
              </small>
            </div>
            <em />
            <button onClick={() => send("pause")}>
              {d.paused ? <Play /> : <Square />}
              {d.paused ? "恢复" : "暂停"}监控
            </button>
          </div>
          <b>轮询设置</b>
          <form
            id="defaults"
            className="parameters"
            onChange={() => S(false)}
            onSubmit={(e) => {
              e.preventDefault();
              send("defaults", [+minutes, +gap, quality, auto]);
              S(true);
            }}
          >
            <label>
              新增作者间隔（分钟）
              <input
                type="number"
                min="5"
                max="60"
                value={minutes}
                required
                onChange={(e) => M(e.target.value)}
              />
            </label>
            <label>
              作者间隔（秒）
              <input
                type="number"
                min="3"
                max="120"
                required
                value={gap}
                onChange={(e) => G(e.target.value)}
              />
            </label>
            <label>
              新增作者画质
              <Quality value={quality} set={Q} />
            </label>
            <label>
              新增作者自动下载
              <input
                type="checkbox"
                checked={auto}
                onChange={(e) => A(e.target.checked)}
              />
            </label>
          </form>
          <div className="row">
            <b>监控作者</b>
            <small>
              {enabled}/{rules.length} 位启用
            </small>
            <em />
            <button
              className="violet"
              disabled={!enabled || d.paused || !!d.cooldown || !!d.running}
              onClick={() => send("checkAll")}
            >
              <RefreshCw />
              立即检测
            </button>
          </div>
          <form
            className="row addAuthor"
            onSubmit={(e) => {
              e.preventDefault();
              if (document.getElementById("defaults").reportValidity())
                send("add", [
                  e.target.uid.value,
                  +minutes,
                  quality,
                  auto,
                  e.target.latest.checked,
                ]);
            }}
          >
            <input
              required
              name="uid"
              placeholder="输入 UP 主 UID 或空间链接"
            />
            <label>
              <input type="checkbox" name="latest" /> 补下最新
            </label>
            <button className="pink">
              <Plus />
              添加作者
            </button>
          </form>
          {rules.map((r) => (
            <Author key={r[6]} {...{ r, d, send, picture }} />
          ))}
        </div>
        <div className="row foot">
          <small>
            {saved ? "已保存轮询设置" : "上次检测 " + when(rules[0]?.[2])}
          </small>
          <em />
          <button className="ghost" onClick={close}>
            关闭
          </button>
          <button form="defaults" className="pink">
            <Check />
            保存配置
          </button>
        </div>
      </div>
    </div>
  );
}
