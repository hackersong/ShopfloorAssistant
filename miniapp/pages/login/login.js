const i18n = require('../../utils/i18n');
// 登录页面
const api = require('../../utils/api');
const app = getApp();

Page({
  data: {
    L: i18n.labels(),
    username: '',
    password: '',
    loading: false,
  },

  onLoad() {
    if (app.isLoggedIn()) {
      wx.switchTab({ url: '/pages/my-tasks/my-tasks' });
    }
  },

  inputUsername(e) { this.setData({ username: e.detail.value }); },
  inputPassword(e) { this.setData({ password: e.detail.value }); },

  async handleLogin() {
    const { username, password } = this.data;
    if (!username.trim()) { wx.showToast({ title: '请输入用户名', icon: 'none' }); return; }
    if (!password) { wx.showToast({ title: '请输入密码', icon: 'none' }); return; }

    this.setData({ loading: true });
    try {
      const res = await api.login(username, password);
      if (res.code === 0) {
        wx.setStorageSync('token', res.data.token);
        app.globalData.token = res.data.token;
        const info = await api.getUserInfo();
        if (info.code === 0) {
          app.globalData.userInfo = info.data;
          if (info.data.language && app.applyLanguage) app.applyLanguage(info.data.language);
        } else {
          app.globalData.userInfo = res.data;
        }
        wx.switchTab({ url: '/pages/my-tasks/my-tasks' });
      } else {
        wx.showToast({ title: res.msg || '登录失败', icon: 'none' });
      }
    } catch (e) {
      wx.showToast({ title: '网络错误，请稍后重试', icon: 'none' });
    }
    this.setData({ loading: false });
  },

  onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);
  },
});
