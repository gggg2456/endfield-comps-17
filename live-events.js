/* 官方版本前瞻直播配置（北京时间 +08:00）
 * - 只填写官方已公布的信息；没有活动时数组留空，页面自动不显示。
 * - visibleFrom：从何时开始在首页显示；start：开播时间；end：直播/回顾结束时间。
 * - url：官方直播源（Bilibili 官方直播间）。
 */
window.__LIVE_EVENTS__ = {
  endfield: [
    {
      id: "ef-anniversary-2-0",
      title: "《明日方舟：终末地》周年庆典 & 2.0 版本前瞻特别节目",
      game: "endfield",
      start: "2026-12-29T19:30:00+08:00",
      preheat: "2026-12-29T19:15:00+08:00",
      end: "2026-12-29T23:59:59+08:00",
      visibleFrom: "2026-12-24T00:00:00+08:00",
      platform: "Bilibili 官方直播间",
      url: "https://live.bilibili.com/1921300321",
      room: "1921300321",
      note: "19:15 预热，19:30 正式开播；官方直播源为终末地 Bilibili 官方直播间。"
    }
  ],
  arknights: [
    {
      id: "ak-special-day-2026",
      title: "明日方舟「特别的一天」片刻分享2026",
      game: "arknights",
      start: "2026-12-23T20:10:00+08:00",
      preheat: "2026-12-23T20:00:00+08:00",
      end: "2026-12-23T23:00:00+08:00",
      visibleFrom: "2026-12-23T00:00:00+08:00",
      platform: "Bilibili 官方直播间",
      url: "https://live.bilibili.com/5555734",
      room: "5555734",
      note: "官方直播源为明日方舟 Bilibili 官方直播间；下一场版本前瞻公布后按同样格式加入即可显示。"
    }
  ]
};
