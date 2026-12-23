import React from "react";
import {
  KeyRound,
  FolderOpen,
  SlidersHorizontal,
  Keyboard,
  Wrench,
} from "lucide-react";
const categories = ["账号管理", "下载配置", "通用设置", "快捷键", "高级设置"];
const icons = [KeyRound, FolderOpen, SlidersHorizontal, Keyboard, Wrench];
export function Preferences({ d, send }) {
  const c = d.category,
    p = d.prefs;
  const action = (key, label) => (
    <button onClick={() => send("preference", key)}>{label}</button>
  );
  const set = (key, value) => send("setting", [key, value]);
  const toggle = (key, title, hint) => (
    <label className="option">
      <div>
        {title}
        <small>{hint}</small>
      </div>
      <input
        type="checkbox"
        role="switch"
        checked={p[key]}
        onChange={(e) => set(key, e.target.checked)}
      />
    </label>
  );
  const field = (key, title, min, max) => (
    <label className="option">
      {title}
      <input
        type="number"
        min={min}
        max={max}
        defaultValue={p[key]}
        onBlur={(e) => {
          const n = Math.min(max, Math.max(min, +e.target.value));
          e.target.value = n;
          set(key, n);
        }}
      />
    </label>
  );
  const path = (key, button) => (
    <div className="tools">
      <input
        key={p[key]}
        defaultValue={p[key]}
        onBlur={(e) => set(key, e.target.value)}
      />
      {action(button, "选择")}
      {key === "download_dir" && action("path", "保存")}
    </div>
  );
  return (
    <article className="prefs">
      <section className="panel">
        <h1>设置</h1>
        <p>管理工作台偏好</p>
        {categories.map((title, n) => {
          const Icon = icons[n];
          return (
            <button
              className={c === n ? "soft" : ""}
              key={title}
              onClick={() => send("category", n)}
            >
              <Icon size={16} />
              {title}
            </button>
          );
        })}
      </section>
      <div>
        {c === 0 && (
          <>
            <section className="panel">
              <h2>当前账号</h2>
              <div className="soft user">{d.info}</div>
              {d.account && (
                <button onClick={() => send("logout")}>退出当前账号</button>
              )}
            </section>
            <section className="panel">
              <h2>登录账号</h2>
              <p>使用哔哩哔哩客户端扫码，或在登录窗口手动验证 Cookie。</p>
              <button className="pink" onClick={() => send("login")}>
                {d.account ? "切换账号" : "扫码或 Cookie 登录"}
              </button>
            </section>
          </>
        )}
        {c === 1 && (
          <>
            <section className="panel">
              <h2>保存位置</h2>
              <p>新任务将使用此目录，已下载文件不会移动。</p>
              {path("download_dir", "directory")}
              <small>{d.feedback[1]}</small>
            </section>
            <section className="panel">
              <h2>下载内容</h2>
              <label className="option">
                默认画质
                <select
                  value={p.default_quality}
                  onChange={(e) => set("default_quality", e.target.value)}
                >
                  {["4K", "1080p", "720p", "仅音频"].map((q) => (
                    <option key={q}>{q}</option>
                  ))}
                </select>
              </label>
              {field("max_concurrent", "并发下载数", 1, 10)}
              {toggle("cover", "视频封面", "单独保存封面图片")}
              {toggle("subtitles", "视频字幕", "下载可用字幕")}
              {toggle("danmaku", "弹幕", "保存视频弹幕文件")}
            </section>
          </>
        )}
        {c === 2 && (
          <>
            <section className="panel">
              <h2>自动监控</h2>
              {field("monitor_interval", "默认轮询间隔（分钟）", 5, 60)}
              {toggle(
                "restore_monitor",
                "启动时自动恢复监控",
                "保留已有监控规则",
              )}
              <button onClick={() => send("nav", 10)}>管理监控规则</button>
            </section>
            <section className="panel">
              <h2>点击关闭窗口时的行为</h2>
              <select
                value={Number(p.close_to_tray)}
                onChange={(e) => set("close_to_tray", e.target.value === "1")}
              >
                <option value="1">关闭窗口，后台运行（保留托盘图标）</option>
                <option value="0">退出应用</option>
              </select>
            </section>
          </>
        )}
        {c === 3 && (
          <section className="panel">
            <h2>快捷键</h2>
            {["Ctrl+K　搜索", "Ctrl+L　解析链接", "Ctrl+4　推荐视频"].map(
              (t) => (
                <div className="option" key={t}>
                  {t}
                </div>
              ),
            )}
          </section>
        )}
        {c === 4 && (
          <section className="panel">
            <h2>FFmpeg 与日志</h2>
            {path("ffmpeg_path", "binary")}
            {action("detect", "检测 FFmpeg")}
            {action("logs", "打开日志目录")}
            <p>{d.feedback[2]}</p>
          </section>
        )}
        {[1, 2, 4].includes(c) && (
          <div className="tools">
            <button className="pink" onClick={() => send("preference", "save")}>
              保存设置
            </button>
            {d.feedback[0]}
          </div>
        )}
      </div>
    </article>
  );
}
