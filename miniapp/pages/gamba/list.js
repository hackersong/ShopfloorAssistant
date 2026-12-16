const i18n = require('../../utils/i18n');
const api = require('../../utils/api');
const app = getApp();

Page({
  data: { L: i18n.labels(), items: [], loading: false, page: 1, hasMore: true },
  onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);

    if (!app.isLoggedIn()) { wx.reLaunch({ url: '/pages/login/login' }); return; }
    this.setData({ page: 1 }, () => this.loadData());
  },
  onPullDownRefresh() {
    this.setData({ page: 1 }, () => this.loadData(() => wx.stopPullDownRefresh()));
  },
  async loadData(done) {
    this.setData({ loading: true });
    try {
      const res = await api.getGambaList(this.data.page);
      const list = (res.data && res.data.items) || [];
      this.setData({
        items: this.data.page === 1 ? list : this.data.items.concat(list),
        hasMore: !!(res.data && res.data.has_more),
        loading: false,
      });
    } catch (e) { this.setData({ loading: false }); }
    if (done) done();
  },
  loadMore() {
    if (!this.data.hasMore || this.data.loading) return;
    this.setData({ page: this.data.page + 1 }, () => this.loadData());
  },
  goDetail(e) {
    wx.navigateTo({ url: `detail?id=${e.currentTarget.dataset.id}` });
  },
});
