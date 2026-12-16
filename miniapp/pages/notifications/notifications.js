const i18n = require('../../utils/i18n');
const api = require('../../utils/api');
const app = getApp();

Page({
  data: { L: i18n.labels(), items: [] },
  onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);

    if (!app.isLoggedIn()) { wx.reLaunch({ url: '/pages/login/login' }); return; }
    this.load();
  },
  onPullDownRefresh() { this.load(() => wx.stopPullDownRefresh()); },
  async load(done) {
    try {
      const res = await api.getNotifications();
      this.setData({ items: (res.data && res.data.items) || [] });
    } catch (e) {}
    if (done) done();
  },
  async open(e) {
    const { id, url } = e.currentTarget.dataset;
    try { await api.readNotification({ id }); } catch (err) {}
    this.load();
    if (url) {
      const path = url.replace(/^\//, '').replace(/\/$/, '');
      const map = {
        'repair_task_detail': '/pages/repair/detail?id=',
        'production_task_detail': '/pages/production/detail?id=',
        'maintenance_task_detail': '/pages/maintenance/detail?id=',
        'inspection_task_detail': '/pages/inspection/detail?id=',
        'fives_task_detail': '/pages/fives/detail?id=',
        'redcard_task_detail': '/pages/redcard/detail?id=',
        'gamba_task_detail': '/pages/gamba/detail?id=',
      };
      const parts = path.split('/');
      const page = map[parts[0]];
      if (page) wx.navigateTo({ url: page + parts[1] });
    }
  },
  async readAll() {
    try { await api.readNotification({ all: true }); this.load(); } catch (e) {}
  },
});
