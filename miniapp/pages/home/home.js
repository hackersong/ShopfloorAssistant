const i18n = require('../../utils/i18n');
const api = require('../../utils/api');
const app = getApp();

Page({
  data: {
    L: i18n.labels(),
    name: '',
    roleName: '',
    avatarText: 'U',
    unread: 0,
    todoCount: 0,
    loading: true,
  },

  onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);

    if (!app.isLoggedIn()) {
      wx.reLaunch({ url: '/pages/login/login' });
      return;
    }
    this.loadHomeData();
  },

  onPullDownRefresh() {
    this.loadHomeData(() => wx.stopPullDownRefresh());
  },

  async loadHomeData(done) {
    try {
      let user = app.globalData.userInfo;
      if (!user) {
        const res = await api.getUserInfo();
        if (res.code === 0) {
          user = res.data;
          app.globalData.userInfo = user;
        }
      }
      const [noticeRes, taskRes] = await Promise.all([
        api.getNotifications().catch(() => null),
        api.getMyTasks('pending').catch(() => null),
      ]);
      const name = user ? (user.name || user.username) : '';
      const roleName = user ? (user.role_name || (user.is_superuser ? '系统管理员' : '车间用户')) : '';
      this.setData({
        name,
        roleName,
        avatarText: name ? name.substring(0, 1) : 'U',
        unread: noticeRes && noticeRes.code === 0 ? (noticeRes.data.unread || 0) : 0,
        todoCount: taskRes && taskRes.code === 0 ? (taskRes.data.tasks || []).length : 0,
        loading: false,
      });
    } catch (e) {
      this.setData({ loading: false });
    }
    if (done) done();
  },

  goCreate() {
    wx.switchTab({ url: '/pages/dispatch/dispatch' });
  },

  goMyTasks(e) {
    const tab = (e && e.currentTarget && e.currentTarget.dataset.tab) || 'pending';
    app.globalData.defaultTaskTab = tab;
    wx.switchTab({ url: '/pages/my-tasks/my-tasks' });
  },

  goClaim() {
    this.goMyTasks('pending');
  },

  goAssigned() {
    this.goMyTasks('in_progress');
  },

  goHandover() {
    wx.navigateTo({ url: '/pages/handover/handover' });
  },

  goNotifications() {
    wx.navigateTo({ url: '/pages/notifications/notifications' });
  },

  goReview() {
    wx.switchTab({ url: '/pages/data-review/data-review' });
  },
});
