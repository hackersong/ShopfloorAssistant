const api = require('../../utils/api');
const app = getApp();
const i18n = require('../../utils/i18n');

const ALL_TYPES = [
  { type: 'production', icon: '📦', title: '生产任务', desc: '按产线派发生产计划' },
  { type: 'maintenance', icon: '🔧', title: '设备保养', desc: '创建保养模板并生成任务' },
  { type: 'inspection', icon: '🔍', title: '设备点检', desc: '创建点检模板并生成任务' },
  { type: 'repair', icon: '🛠', title: '设备维修', desc: '创建故障维修工单' },
  { type: 'fives', icon: '🧹', title: '5S 管理', desc: '创建5S模板并生成任务' },
  { type: 'redcard', icon: '🔴', title: '红牌任务', desc: '创建红牌整改任务' },
  { type: 'gamba', icon: '🚶', title: '巡线管理', desc: '创建 Gemba Walk 巡线任务' },
];

Page({
  data: {
    L: i18n.labels(),
    types: [],
    loading: true,
    username: '',
  },

  async onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);

    await this.loadPermissions();
  },

  async loadPermissions() {
    let userInfo = app.globalData.userInfo;
    try {
      const res = await api.getUserInfo();
      if (res.code === 0) {
        userInfo = res.data;
        app.globalData.userInfo = userInfo;
      }
    } catch (e) {}

    let allowed = [];
    if (userInfo && userInfo.permissions) {
      allowed = Object.keys(userInfo.permissions).filter(
        (key) => userInfo.permissions[key] && userInfo.permissions[key].edit
      );
    } else if (userInfo && Array.isArray(userInfo.can_create)) {
      allowed = userInfo.can_create;
    }

    this.setData({
      types: ALL_TYPES.filter((item) => allowed.includes(item.type)),
      username: userInfo ? (userInfo.name || userInfo.username) : '',
      loading: false,
    });
  },

  openType(e) {
    const type = e.currentTarget.dataset.type;
    wx.navigateTo({ url: '/pages/task-create/task-create?type=' + type });
  },

  goBack() {
    wx.navigateBack();
  },
});
