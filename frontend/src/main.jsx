import { Monitor } from "./monitor";
import { Preferences } from "./preferences";
import React, { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  Home,
  Search,
  User,
  Radio,
  Sparkles,
  FolderOpen,
  Heart,
  Star,
  Bell,
  Users,
  Activity,
  Settings,
  PanelLeftClose,
  PanelLeftOpen,
  Video,
  HardDrive,
  Download,
  Clock,
  ChevronUp,
  ChevronDown,
  TvMinimalPlay,
} from "lucide-react";
import { Hero } from "./hero";
import "./index.css";
import "./workbench.css";
import { Library, Posters } from "./media";

let bridge;
const icons = [
  Home,
  Search,
  User,
  Radio,
  Sparkles,
  FolderOpen,
  Heart,
  Star,
  Bell,
  Users,
  Activity,
  Settings,
];
const send = (action, value = null) =>
  bridge.act(action, JSON.stringify(value));
const go = (i) => send("nav", i);
const picture = (url) =>
  /^https?:\/\/([\w-]+\.)+hdslb\.com\//.test(url)
    ? url.replace("http:", "https:")
    : url?.startsWith("//")
      ? picture("https:" + url)
      : undefined;
const quality = ["4K", "1080p", "720p", "仅音频"];
function Select({ values, value, change }) {
  return (
    <select value={value} onChange={(e) => change(e.target.value)}>
      {values.map((v, i) => (
        <option key={i}>{v}</option>
      ))}
    </select>
  );
}
function Page({ d }) {
  const i = d.i;
  const [query, Q] = useState(""),
    [type, T] = useState(0),
    [q, S] = useState(d.quality),
    [picked, P] = useState([]),
    [minutes, M] = useState(d.interval),
    [auto, A] = useState(true),
    [latest, L] = useState(false);
  const ids = d.videos?.map((v) => v.bvid) || [];
  useEffect(() => P([]), [ids.join(",")]);
  if (i === 10) return <Monitor picture={picture} d={d} send={send} />;
  if (i === 5) return <Library {...{ d, send, picture }} />;
  if ((i === 2 && d.profile) || (i === 7 && d.account))
    return (
      <Posters
        key={i}
        {...{ d, send, picture, q, S, quality, picked, P, ids, query, Q }}
      />
    );
  if (i === 11) return <Preferences d={d} send={send} />;
  if (!i)
    return (
      <Hero
        status={d.status}
        setView={(view) =>
          go({ search: 1, link: 2, recommended: 4, collected: 7 }[view])
        }
      >
        <div className="grid grid-cols-4 gap-3">
          {[Video, HardDrive, Download, Clock].map((Icon, n) => (
            <button
              className="stat panel"
              key={n}
              onClick={() => (n === 1 ? send("folder") : go(5))}
            >
              <Icon
                size={18}
                color={["#ff2c55", "#805cff", "#aa72ff", "#00b783"][n]}
              />
              <strong className="truncate w-full" title={d.stats[n]}>
                {d.stats[n]}
              </strong>
              <small>{["已下载", "占用空间", "今日下载", "最近记录"][n]}</small>
            </button>
          ))}
        </div>
      </Hero>
    );
  const types = i === 1 ? ["视频", "UP主"] : ["直播间号", "UP主 UID"];
  const login = !d.account && ([6, 7].includes(i) || (i === 9 && d.remote));
  return (
    <article>
      <header>
        <h1>{i === 10 ? "监控中心" : d.names[i]}</h1>
        {i === 9 && (
          <Select
            values={["本地监控", "我的关注"]}
            value={d.remote ? "我的关注" : "本地监控"}
            change={() => send("remote", 1 - d.remote)}
          />
        )}
        {i === 8 && (
          <>
            <button onClick={() => send("read")}>全部标为已读</button>
            <button onClick={() => send("clear")}>清空通知</button>
          </>
        )}
        {i === 10 && (
          <button onClick={() => send("pause")}>
            {d.paused ? "恢复监控" : "暂停监控"}
          </button>
        )}
        {[3, 4, 6, 7, 9].includes(i) && !login && (
          <button onClick={() => send("refresh")}>刷新</button>
        )}
      </header>
      {login ? (
        <div className="panel empty">
          请先登录 B站账号
          <button className="pink" onClick={() => send("account")}>
            登录账号
          </button>
        </div>
      ) : (
        <>
          {[1, 2, 3, 10].includes(i) && (
            <form
              className="panel tools"
              onSubmit={(e) => {
                e.preventDefault();
                if (query.trim())
                  i === 10
                    ? send("add", [query, +minutes, q, auto, latest])
                    : send("query", [query, type]);
              }}
            >
              {[1, 3].includes(i) && (
                <Select
                  values={types}
                  value={types[type]}
                  change={(v) => T(types.indexOf(v))}
                />
              )}
              <input
                autoFocus
                value={query}
                onChange={(e) => Q(e.target.value)}
                placeholder={
                  {
                    1: "输入关键词或 UP 主昵称",
                    2: "UID、空间链接、BV 号或视频链接",
                    3: "输入" + types[type],
                    10: "UID 或空间链接",
                  }[i]
                }
              />
              {i === 10 && (
                <>
                  <input
                    type="number"
                    min="5"
                    max="60"
                    required
                    value={minutes}
                    onChange={(e) => M(e.target.value)}
                  />
                  分钟
                  <Select values={quality} value={q} change={S} />
                  <label>
                    <input
                      type="checkbox"
                      checked={auto}
                      onChange={() => A(!auto)}
                    />{" "}
                    自动下载
                  </label>
                  <label>
                    <input
                      type="checkbox"
                      checked={latest}
                      onChange={() => L(!latest)}
                    />{" "}
                    补下最新
                  </label>
                </>
              )}
              <button className="pink">
                {{ 1: "搜索", 2: "解析", 3: "查询", 10: "添加监控" }[i]}
              </button>
            </form>
          )}
          {d.profile && (
            <>
              <section className="profile panel">
                <img src={picture(d.profile.face)} />
                <div>
                  <h1>{d.profile.name}</h1>
                  <button onClick={() => send("copy")}>@{d.profile.mid}</button>
                  <button onClick={() => send("follow")}>{d.follow}</button>
                  <button className="soft" onClick={() => send("watch")}>
                    {d.watch}
                  </button>
                </div>
                {d.metrics.map(([v, k]) => (
                  <span key={k}>
                    <b>{v}</b> {k}
                  </span>
                ))}
              </section>
              <div className="tools">
                {d.tabs.map((t, n) => (
                  <button
                    key={n}
                    className={n === d.tab ? "soft" : ""}
                    onClick={() => send("tab", n)}
                  >
                    {t}
                  </button>
                ))}
                <button onClick={() => send("refresh")}>重新加载</button>
                <button onClick={() => send("every")}>下载全部</button>
              </div>
            </>
          )}
          {d.groups?.length > 0 && (
            <Select
              values={d.groups}
              value={d.groups[d.group]}
              change={(v) => send("group", d.groups.indexOf(v))}
            />
          )}
          {d.message && <p>{d.message}</p>}
          {d.authors?.map((a) => (
            <button
              className="panel author"
              key={a.mid}
              onClick={() => send("space", a.mid)}
            >
              <img src={picture(a.face)} />
              <b>{a.name}</b>
              {a.fans} 粉丝 · {a.videos} 投稿
            </button>
          ))}
          {!!ids.length && (
            <>
              <div className="tools">
                <button
                  onClick={() => P(picked.length === ids.length ? [] : ids)}
                >
                  {picked.length === ids.length ? "取消全选" : "全选本页"}
                </button>
                <Select values={quality} value={q} change={S} />
                <button
                  className="pink"
                  disabled={!picked.length}
                  onClick={() => send("download", [picked, q])}
                >
                  下载选中 · {picked.length}
                </button>
              </div>
              <section className="gallery">
                {d.videos.map((v) => (
                  <div className="panel video" key={v.bvid}>
                    <label>
                      <input
                        type="checkbox"
                        checked={picked.includes(v.bvid)}
                        onChange={() =>
                          P(
                            picked.includes(v.bvid)
                              ? picked.filter((k) => k !== v.bvid)
                              : [...picked, v.bvid],
                          )
                        }
                      />
                    </label>
                    <button
                      className="previewCover"
                      onClick={() => send("preview", v.bvid)}
                    >
                      <img src={picture(v.pic)} loading="lazy" />
                    </button>
                    <label>
                      <b>{v.title}</b>
                    </label>
                    <button
                      onClick={() =>
                        send("space", v.creator?.mid || d.profile?.mid)
                      }
                    >
                      {v.creator?.name || d.profile?.name}
                    </button>
                    <small>
                      {v.bvid} · {v.play ?? "—"} 播放 ·{" "}
                      {typeof v.duration === "number"
                        ? Math.floor(v.duration / 60) +
                          ":" +
                          String(v.duration % 60).padStart(2, "0")
                        : v.duration}
                    </small>
                  </div>
                ))}
              </section>
            </>
          )}
          {d.rows?.length > 0 ? (
            <div className="panel tablebox">
              <table>
                <thead>
                  <tr>
                    {d.headers.map((h) => (
                      <th key={h}>{h}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {d.rows.map((row, r) => (
                    <tr key={r}>
                      {row.map((cell, c) => (
                        <td key={c}>
                          {Array.isArray(cell) ? (
                            cell.map(([id, label, on]) => (
                              <button
                                key={id}
                                disabled={!on}
                                onClick={() => send("button", id)}
                              >
                                {label}
                              </button>
                            ))
                          ) : i === 5 && c === 2 ? (
                            <>
                              <progress value={parseInt(cell)} max="100" />{" "}
                              {cell}
                            </>
                          ) : (
                            cell
                          )}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            d.rows && (
              <div className="panel empty">
                {
                  {
                    3: "查询直播间后可添加监控",
                    5: "暂无下载任务",
                    9: "暂无作者",
                    10: "添加 UP 主后将在这里显示监控状态",
                  }[i]
                }
              </div>
            )
          )}
          {d.notes && (
            <section className="panel">
              {d.notes.length ? (
                d.notes.map(([id, msg]) => (
                  <button
                    className="note"
                    key={id}
                    onClick={() => send("note", id)}
                  >
                    {msg}
                  </button>
                ))
              ) : (
                <div className="empty">暂无通知</div>
              )}
            </section>
          )}
          {(d.next || d.prev) && (
            <div className="tools">
              <button disabled={!d.prev} onClick={() => send("prev")}>
                上一页
              </button>
              {d.page}
              <button disabled={!d.next} onClick={() => send("next")}>
                下一页
              </button>
            </div>
          )}
        </>
      )}
    </article>
  );
}
function App() {
  const [d, set] = useState(null),
    [small, collapse] = useState(false),
    [menu, popup] = useState(false),
    [mini, hide] = useState(false);
  useEffect(() => {
    let last = "",
      busy = false;
    const poll = () => {
      if (busy) return;
      busy = true;
      bridge.snapshot((raw) => {
        busy = false;
        if (raw !== last && raw !== "{}") {
          last = raw;
          set(JSON.parse(raw));
        }
      });
    };
    poll();
    const timer = setInterval(poll, 350);
    return () => clearInterval(timer);
  }, []);
  if (!d) return null;
  return (
    <div className="shell" onClick={() => popup(false)}>
      <aside className={small ? "small" : ""}>
        <button className="brand" onClick={() => go(0)}>
          <TvMinimalPlay size={27} />
          {!small && (
            <div>
              Better-Bilibili<small>本地媒体工作台</small>
            </div>
          )}
        </button>
        <button className="caption" onClick={() => collapse(!small)}>
          {!small && "导航"}
          {small ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
        </button>
        <nav>
          {d.names.map((n, i) => {
            const Icon = icons[i];
            return (
              <button
                title={n}
                key={n}
                className={d.i === i ? "soft" : ""}
                onClick={() => go(i)}
              >
                <Icon size={18} />
                {!small && n}
                {i === 5 && d.count > 0 && (
                  <span className="queueCount">{d.count}</span>
                )}
                {i === 8 && d.unread && " •"}
              </button>
            );
          })}
        </nav>
        {menu && (
          <div className="panel popup">
            <b>{d.account}</b>
            <small>● 已登录</small>
            <button onClick={() => go(11)}>账号与设置</button>
            <button onClick={() => send("logout")}>退出当前账号</button>
          </div>
        )}
        <button
          className="account"
          onClick={(e) => {
            e.stopPropagation();
            d.account ? popup(!menu) : send("account");
          }}
        >
          <span>{d.account?.[0] || "B"}</span>
          {!small && (d.account || "未登录")}
        </button>
      </aside>
      <main key={d.i}>
        <Page d={d} />
      </main>
      <footer>
        {!mini && (
          <>
            <button onClick={() => go(5)}>进度 {d.count || ""}</button>
            <button onClick={() => send("logs")}>日志</button>
            <button title="打开下载目录" onClick={() => send("folder")}>
              <FolderOpen size={16} />
            </button>
          </>
        )}
        <button onClick={() => hide(!mini)}>
          {mini ? <ChevronDown size={16} /> : <ChevronUp size={16} />}
        </button>
      </footer>
    </div>
  );
}
new QWebChannel(qt.webChannelTransport, (channel) => {
  bridge = channel.objects.desktop;
  createRoot(document.getElementById("root")).render(<App />);
});
