import React, { useState } from "react";
import {
  Activity,
  Users,
  RefreshCw,
  SlidersHorizontal,
  Download,
  Search,
  MessageSquare,
  X,
} from "lucide-react";
import "./monitor.css";

const time = (t) =>
  t ? new Date(t * 1000).toLocaleTimeString("zh-CN", { hour12: false }) : "—";
export function Monitor({ d, send }) {
  const [modal, set] = useState(""),
    [filter, F] = useState("全部");
  const rules = d.rules || [],
    enabled = rules.filter((r) => r[1]),
    active = !d.paused && enabled.length > 0;
  const state = d.paused ? "已暂停" : active ? "运行中" : "就绪";
  const events = d.activity.length
    ? d.activity
    : rules
        .filter((r) => r[2])
        .map(([name, , t, error]) => [
          t,
          name + " · " + (error ? "检测失败 " + error : "检测完成"),
        ]);
  const failed = (m) => m.includes("失败");
  const errors = events.filter(([, m]) => failed(m)).length;
  const authors = () => set("作者管理");
  return (
    <article className="media center">
      <header>
        <Activity />
        <div>
          <h1>
            监控中心 <mark>{state}</mark>
          </h1>
          <small>监控 UP 主最新投稿，发现新视频时通知或自动下载。</small>
        </div>
        <em />
        <button onClick={() => send("refresh")}>
          <RefreshCw />
          刷新
        </button>
        <button onClick={authors}>
          <Users />
          作者管理
        </button>
        <button className="pink" onClick={() => set("自动设置")}>
          <SlidersHorizontal />
          自动设置
        </button>
      </header>
      <section className="panel">
        <header>
          <div>
            <b>监控概览</b>
            <small>当前有 {active ? enabled.length : 0} 位作者正在监控</small>
          </div>
          <em />
          <button
            className="pink"
            onClick={() =>
              !d.paused && !enabled.length ? authors() : send("pause")
            }
          >
            {d.paused
              ? "恢复自动监控"
              : active
                ? "暂停自动监控"
                : "开启自动监控"}
          </button>
        </header>
        <div className="numbers">
          <div>
            运行状态<b>{d.running ? d.running + " 个任务检测中" : state}</b>
          </div>
          <div>
            已启用作者
            <b>
              {enabled.length} / {rules.length}
            </b>
          </div>
          <div>
            最近活动<b>{time(events[0]?.[0])}</b>
          </div>
        </div>
      </section>
      <section className="panel">
        <b>已启用监控</b>
        <small>在作者管理中调整各位 UP 主的检测间隔和下载画质。</small>
        {enabled.length ? (
          <div className="module">
            <header>
              <Download />
              <div>
                <b>作品监控</b>
                <small>创作者更新、自动下载</small>
              </div>
              <em />
              <mark>{state}</mark>
            </header>
            <header>
              <small>
                {enabled.length} 位作者 · {enabled.filter((r) => r[4]).length}{" "}
                位自动下载
              </small>
              <em />
              <button onClick={authors}>
                <Users />
                管理作者
              </button>
            </header>
          </div>
        ) : (
          <button onClick={authors}>添加监控作者</button>
        )}
      </section>
      <section className="panel">
        <header>
          <Search />
          <b>最近活动</b>
          <small>{events.length} 条</small>
          <em />
          <small>
            成功 {events.length - errors} · 异常 {errors}
          </small>
        </header>
        {["全部", "成功", "异常"].map((x) => (
          <button
            key={x}
            className={filter === x ? "pink" : ""}
            onClick={() => F(x)}
          >
            {x}
          </button>
        ))}
        {!events.length && <p>暂无检测记录</p>}
        {events
          .filter(
            ([, m]) => filter === "全部" || failed(m) === (filter === "异常"),
          )
          .map(([t, m], i) => (
            <div className={"event " + (failed(m) ? "bad" : "")} key={i}>
              <MessageSquare />
              <div>
                {m}
                <small>作品监控</small>
              </div>
              <em />
              <small>{time(t)}</small>
            </div>
          ))}
      </section>
      {modal && (
        <div className="curtain" onClick={() => set("")}>
          <section className="panel" onClick={(e) => e.stopPropagation()}>
            <header>
              <b>{modal}</b>
              <em />
              <button onClick={() => set("")}>
                <X />
              </button>
            </header>
            {modal === "自动设置" ? (
              <>
                <header>
                  自动监控 · {state}
                  <em />
                  <button onClick={() => send("pause")}>
                    {d.paused ? "恢复" : "暂停"}
                  </button>
                </header>
                <button
                  onClick={() => {
                    send("nav", 11);
                    send("category", 2);
                  }}
                >
                  启动与默认监控设置
                </button>
                <button onClick={authors}>按作者配置自动下载</button>
              </>
            ) : (
              <>
                <form
                  className="tools"
                  onSubmit={(e) => {
                    e.preventDefault();
                    const f = new FormData(e.currentTarget);
                    send("add", [
                      f.get("uid"),
                      +f.get("minutes"),
                      f.get("quality"),
                      f.has("auto"),
                      f.has("latest"),
                    ]);
                  }}
                >
                  <input name="uid" placeholder="UID 或空间链接" required />
                  <input
                    name="minutes"
                    type="number"
                    min="5"
                    max="60"
                    required
                    defaultValue={d.interval}
                  />
                  分钟
                  <select name="quality" defaultValue={d.quality}>
                    {["4K", "1080p", "720p", "仅音频"].map((q) => (
                      <option key={q}>{q}</option>
                    ))}
                  </select>
                  <label>
                    <input name="auto" type="checkbox" defaultChecked />{" "}
                    自动下载
                  </label>
                  <label>
                    <input type="checkbox" name="latest" /> 补下最新
                  </label>
                  <button className="pink">添加监控</button>
                </form>
                <table>
                  <thead>
                    <tr>
                      {d.headers.map((h, n) => (
                        <th key={n}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {d.rows.map((row, n) => (
                      <tr key={n}>
                        {row.map((cell, k) => (
                          <td key={k}>
                            {Array.isArray(cell)
                              ? cell.map(([id, text, on]) => (
                                  <button
                                    key={id}
                                    disabled={!on}
                                    onClick={() => send("button", id)}
                                  >
                                    {text}
                                  </button>
                                ))
                              : cell}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
          </section>
        </div>
      )}
    </article>
  );
}
