const i18n = require('../../utils/i18n');
// 生产任务列表
const api = require('../../utils/api');
const app = getApp();

Page({
  data: {
    L: i18n.labels(),
    items: [],
    loading: false,
    page: 1,
    hasMore: true,
  },

  onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);

    if (!app.isLoggedIn()) { wx.reLaunch({ url: '/pages/login/login' }); return; }
    this.loadData();
  },

  async loadData() {
    this.setData({ loading: true });
    try {
      const res = await api.getProductionList(this.data.page);
      if (res.code === 0) {
        const list = res.data.items || [];
        this.setData({
          items: this.data.page === 1 ? list : [...this.data.items, ...list],
          hasMore: res.data.has_more,
          loading: false,
        });
      }
    } catch (e) {
      this.setData({ loading: false });
    }
  },

  loadMore() {
    if (!this.data.hasMore || this.data.loading) return;
    this.setData({ page: this.data.page + 1 }, () => this.loadData());
  },

  goDetail(e) {
    const id = e.currentTarget.dataset.id;
    wx.navigateTo({ url: `detail?id=${id}` });
  },
});
