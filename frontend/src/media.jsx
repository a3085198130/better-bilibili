import { Folders } from "./collections";
import React, { useState } from "react";
import {
  FolderOpen,
  Star,
  Heart,
  RefreshCw,
  Download,
  User,
  Eye,
  Play,
  Trash2,
  CircleCheck,
  TriangleAlert,
  Copy,
  Grid2x2,
  Square,
  Video,
} from "lucide-react";
import "./media.css";

const date = (t) => (t ? new Date(t * 1000).toLocaleDateString("zh-CN") : "");
const labels = {
  waiting: "等待中",
  downloading: "下载中",
  completed: "已完成",
  failed: "失败",
  paused: "已暂停",
  cancelled: "已取消",
};
export function Library({ d, send, picture }) {
  const [filter, F] = useState(""),
    [query, Q] = useState(""),
    [order, O] = useState("最新优先"),
    [type, T] = useState("全部类型"),
    [limit, L] = useState(24);
  const all = d.tasks || [],
    count = (s) => all.filter((t) => t.status === s).length;
  const rows = all.filter(
    (t) =>
      (!filter || filter === t.status) &&
      [t.title, t.path, t.author]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()) &&
      (type === "全部类型" || (type === "音频") === (t.quality === "仅音频")),
  );
  if (order === "最早优先") rows.reverse();
  if (order === "最大优先") rows.sort((a, b) => b.size - a.size);
  return (
    <article className="media">
      <header>
        <h1>
          <FolderOpen />
          我的下载
        </h1>
        <small>{d.count} 个进行中</small>
        <small>{count("completed")} 个已完成</small>
        <em />
        <button
          className="mint"
          onClick={() => F(filter === "completed" ? "" : "completed")}
        >
          <CircleCheck />
          完成记录 {count("completed")}
        </button>
        <button
          className="danger"
          onClick={() => F(filter === "failed" ? "" : "failed")}
        >
          <TriangleAlert />
          下载失败 {count("failed")}
        </button>
        <button onClick={() => send("folder")}>
          <FolderOpen />
          打开目录
        </button>
        <button
          onClick={() => {
            send("sync");
            F("");
            Q("");
            T("全部类型");
          }}
        >
          <RefreshCw />
          同步
        </button>
      </header>
      <header>
        <input
          style={{ flex: 1 }}
          placeholder="搜索文件名、作者..."
          value={query}
          onChange={(e) => Q(e.target.value)}
        />
        <select value={type} onChange={(e) => T(e.target.value)}>
          {["全部类型", "视频", "音频"].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        <select value={order} onChange={(e) => O(e.target.value)}>
          {["最新优先", "最早优先", "最大优先"].map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        <select value={filter} onChange={(e) => F(e.target.value)}>
          <option value="">下载历史</option>
          {Object.entries(labels).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </header>
      <header>
        <Video />
        {labels[filter] || "全部任务"}（{rows.length}）<em />
        <small>
          已显示 {Math.min(limit, rows.length)} / {rows.length}
        </small>
      </header>
      <div className="files">
        {rows.slice(0, limit).map((t) => {
          const act = (c) => send("task", [t.id, c]),
            done = t.status === "completed",
            busy = ["waiting", "downloading"].includes(t.status),
            [pc, speed, eta] = t.progress;
          return (
            <section key={t.id}>
              <div className="detail">
                <div className="thumb">
                  {picture(t.cover) && <img src={picture(t.cover)} />}
                  <span>{t.quality}</span>
                </div>
                <div>
                  <b title={t.title}>
                    {t.title} · P{t.part || 1}
                  </b>
                  <p>
                    {labels[t.status]}　
                    {done
                      ? (t.size / 1048576).toFixed(2) + " MB"
                      : Math.floor(pc) + "%"}
                  </p>
                  <p>
                    {date(t.date)}　@{t.author || "未知作者"}
                  </p>
                  {busy && (
                    <>
                      <progress max="100" value={pc} />
                      <p>
                        {(speed / 1048576).toFixed(2)} MB/s　
                        {eta >= 0 && eta + " 秒"}
                      </p>
                    </>
                  )}
                  {t.error ? (
                    <div className="reason">{t.error}</div>
                  ) : (
                    <p title={t.path}>{t.path}</p>
                  )}
                </div>
              </div>
              <div className="ops">
                {done ? (
                  <>
                    <button className="pink" onClick={() => act("play")}>
                      <Play />
                      播放
                    </button>
                    <button onClick={() => act("folder")}>
                      <FolderOpen />
                      定位
                    </button>
                  </>
                ) : (
                  <>
                    <button
                      className="pink"
                      onClick={() =>
                        act(
                          busy
                            ? "pause"
                            : t.status === "paused"
                              ? "resume"
                              : "retry",
                        )
                      }
                    >
                      {busy ? "暂停" : t.status === "paused" ? "继续" : "重试"}
                    </button>
                    {(busy || t.status === "paused") && (
                      <button onClick={() => act("cancel")}>取消</button>
                    )}
                  </>
                )}
                <button className="danger" onClick={() => act("delete")}>
                  <Trash2 />
                  删除记录
                </button>
              </div>
            </section>
          );
        })}
      </div>
      {!rows.length && <div className="empty">暂无符合条件的下载记录</div>}
      {limit < rows.length && (
        <button onClick={() => L(limit + 24)}>加载更多</button>
      )}
    </article>
  );
}

export function Posters({
  d,
  send,
  picture,
  q,
  S,
  quality,
  picked,
  P,
  ids,
  query,
  Q,
}) {
  const [select, A] = useState(false),
    [folders, B] = useState(false),
    p = d.profile;
  if (folders && !p)
    return <Folders {...{ d, send, picture }} back={() => B(false)} />;
  const download = (list) => send("download", [list, q]);
  return (
    <article className="media">
      {p ? (
        <>
          <section className="profile panel">
            <img src={picture(p.face)} />
            <div>
              <h1>{p.name}</h1>
              <button onClick={() => send("copy")}>
                @{p.mid}
                <Copy />
              </button>
              <button onClick={() => send("follow")}>{d.follow}</button>
              <button
                className={d.watch.includes("不再") ? "danger" : "mint"}
                onClick={() => send("watch")}
              >
                <Download />
                {d.watch}
              </button>
            </div>
            {d.metrics.map(([v, k]) => (
              <span key={k}>
                <b>{v || "—"}</b> {k}
              </span>
            ))}
          </section>
          <details>
            <summary>解析其他 UID 或视频链接</summary>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                send("query", [query, 0]);
              }}
            >
              <input value={query} onChange={(e) => Q(e.target.value)} />
              <button>解析</button>
            </form>
          </details>
        </>
      ) : (
        <header>
          <h1>
            <Star />
            收藏视频
          </h1>
          <em />
          <div className="switch">
            <button
              className={!folders ? "danger" : ""}
              onClick={() => B(false)}
            >
              <Heart />
              收藏视频
            </button>
            <button className={folders ? "danger" : ""} onClick={() => B(true)}>
              <FolderOpen />
              收藏夹
            </button>
          </div>
        </header>
      )}
      {p &&
        d.groups?.map((g, n) => (
          <button
            key={n}
            className={d.group === n ? "danger" : ""}
            onClick={() => {
              send("group", n);
              B(false);
            }}
          >
            {g}
          </button>
        ))}
      <header>
        {p ? (
          d.tabs.map((t, n) => {
            const Icon = [Grid2x2, FolderOpen, Heart][n];
            return (
              <button
                key={n}
                className={"line " + (n === d.tab ? "active" : "")}
                onClick={() => send("tab", n)}
              >
                <Icon />
                {t}
              </button>
            );
          })
        ) : (
          <>
            <b>{d.groups?.[d.group] || "收藏视频"}</b>
            <small>已加载 {ids.length} 个视频</small>
          </>
        )}
        <em />
        <select value={q} onChange={(e) => S(e.target.value)}>
          {quality.map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
        <button onClick={() => send("refresh")}>
          <RefreshCw />
          {p ? "重新加载" : "刷新"}
        </button>
        <button
          onClick={() => {
            A(!select);
            P([]);
          }}
        >
          <Square />
          {select ? "退出选择" : "选择作品"}
        </button>
        {select && (
          <button onClick={() => P(picked.length === ids.length ? [] : ids)}>
            {picked.length === ids.length ? "取消全选" : "全选本页"}
          </button>
        )}
        <button
          className="pink"
          disabled={select ? !picked.length : !ids.length}
          onClick={() =>
            select ? download(picked) : p ? send("every") : download(ids)
          }
        >
          <Download />
          {select
            ? "下载选中 " + picked.length
            : p
              ? "下载全部"
              : "下载当前列表"}
        </button>
      </header>
      {d.message && <p>{d.message}</p>}
      <div className="posters">
        {d.videos.map((v) => {
          const id = v.bvid,
            author = v.creator || p,
            chosen = picked.includes(id);
          return (
            <div className={"poster " + (chosen ? "chosen" : "")} key={id}>
              <img loading="lazy" src={picture(v.pic)} />
              <button
                className="surface"
                aria-label={v.title}
                onClick={() =>
                  select
                    ? P(
                        chosen
                          ? picked.filter((x) => x !== id)
                          : [...picked, id],
                      )
                    : send("preview", id)
                }
              />
              <span>{date(v.created) || id}</span>
              <span>{select ? (chosen ? "已选" : "选择") : "视频"}</span>
              {!p && <Star fill="gold" color="gold" />}
              <div className="rail">
                {author?.mid && (
                  <button
                    title="用户主页"
                    onClick={() => send("space", author.mid)}
                  >
                    <User />
                  </button>
                )}
                <button title="打开视频" onClick={() => send("preview", id)}>
                  <Eye />
                </button>
                <button title="下载" onClick={() => download([id])}>
                  <Download />
                </button>
              </div>
              <div className="posterCaption">
                <div title={v.title}>{v.title}</div>
                <button
                  disabled={!author?.mid}
                  onClick={() => send("space", author.mid)}
                >
                  @{author?.name || id}
                </button>
                <span>
                  {typeof v.duration === "number"
                    ? Math.floor(v.duration / 60) +
                      ":" +
                      String(v.duration % 60).padStart(2, "0")
                    : v.duration}
                </span>
              </div>
            </div>
          );
        })}
      </div>
      <header>
        <button disabled={!d.prev} onClick={() => send("prev")}>
          上一页
        </button>
        {d.page}
        <button disabled={!d.next} onClick={() => send("next")}>
          下一页
        </button>
      </header>
    </article>
  );
}
