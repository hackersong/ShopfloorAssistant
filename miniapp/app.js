// 车间助手 - 微信小程序
const api = require('./utils/api');
const i18n = require('./utils/i18n');

App({
  globalData: {
    userInfo: null,
    token: '',
    // 微信开发者工具沙箱无法访问宿主机的 127.0.0.1，改用本机局域网 IP。
    // 如 IP 变化，可在开发者工具控制台执行：wx.setStorageSync('apiBaseUrl', 'http://<新IP>:8000')
    baseUrl: wx.getStorageSync('apiBaseUrl') || 'http://192.168.1.10:8000', // 开发环境，上线改为生产地址
    defaultTaskTab: 'pending',
    lang: wx.getStorageSync('lang') || 'zh',
  },

  onLaunch() {
    // 检查登录状态
    const token = wx.getStorageSync('token');
    if (token) {
      this.globalData.token = token;
      // 验证 Token 有效性
      api.getUserInfo().then(res => {
        if (res.code === 0) {
          this.globalData.userInfo = res.data;
          if (res.data.language) this.applyLanguage(res.data.language);
          this.checkRedirect();
        } else {
          this.clearLogin();
        }
      }).catch(() => {
        // 网络错误，仍然允许使用（可能是离线模式）
      });
    }
  },

  applyLanguage(lang) {
    const l = lang === 'en' ? 'en' : 'zh';
    this.globalData.lang = l;
    wx.setStorageSync('lang', l);
    i18n.applyTabBar(l);
  },

  checkRedirect() {
    i18n.applyTabBar(this.globalData.lang);
    const pages = getCurrentPages();
    if (pages.length === 0 || pages[pages.length - 1].route === 'pages/login/login') {
      wx.switchTab({ url: '/pages/my-tasks/my-tasks' });
    }
  },

  clearLogin() {
    this.globalData.token = '';
    this.globalData.userInfo = null;
    wx.removeStorageSync('token');
    wx.reLaunch({ url: '/pages/login/login' });
  },

  isLoggedIn() {
    return !!this.globalData.token;
  },

  hasPerm(module, action = 'view') {
    const ui = this.globalData.userInfo;
    if (!ui) return false;
    if (module === 'admin' || module === 'admin_data') {
      return ui.is_admin === true;
    }
    if (ui.permissions && ui.permissions[module]) {
      return !!ui.permissions[module][action];
    }
    if (ui.is_admin === true) return true;
    const roles = ui.roles || [];
    const maps = {
      'production': ['planner', 'prod_leader', 'group_leader', 'production'],
      'maintenance': ['maintenance_engineer', 'equipment'],
      'inspection': ['prod_leader', 'group_leader', 'equipment', 'production'],
      'repair': ['repair_engineer', 'maintenance_leader', 'equipment', 'production'],
      'fives': ['prod_leader', 'group_leader', 'lean', 'production'],
      'redcard': ['prod_leader', 'group_leader', 'lean', 'production'],
      'data_review': ['prod_leader', 'maintenance_leader', 'lean', 'equipment', 'production'],
      'gamba': ['prod_leader', 'group_leader', 'lean', 'equipment'],
    };
    return roles.some(r => (maps[module] || []).includes(r));
  },
});
