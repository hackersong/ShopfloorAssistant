const i18n = require('../../utils/i18n');
// 数据复盘页面
const api = require('../../utils/api');
const app = getApp();

Page({
  data: {
    L: i18n.labels(),
    // 级联选择
    factories: [], selectedFactory: '', selectedFactoryIdx: -1,
    workshops: [], selectedWorkshop: '', selectedWorkshopIdx: -1,
    lines: [], selectedLine: '', selectedLineIdx: -1,
    equipment: [], selectedEquipment: '', selectedEquipmentIdx: -1,

    // 统计周期
    weekStart: 'all',
    periodOpts: ['全部时间', '最近7天', '最近30天'],
    periodVals: ['all', 'last7', 'last30'],
    periodIdx: 0,

    // 设备档案
    showProfile: false, profile: null, profileTab: 'maintenance',

    // 图表数据
    stats: null,
    showBreakdown: false, breakdownTitle: '', breakdownData: [],
    canViewEngineer: false,
  },

  async onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);

    if (!app.isLoggedIn()) { wx.reLaunch({ url: '/pages/login/login' }); return; }
    let info = app.globalData.userInfo;
    try {
      const res = await api.getUserInfo();
      if (res.code === 0) {
        info = res.data;
        app.globalData.userInfo = info;
      }
    } catch (e) {}
    const roles = info && info.roles ? info.roles : [];
    this.setData({
      canViewEngineer: roles.includes('admin') || roles.includes('maintenance_leader') || roles.includes('factory_management'),
    });
    this.loadFactories();
    this.loadStats();
  },

  // ---- 级联 ----
  async loadFactories() {
    try {
      const res = await api.getFactories();
      if (res.code === 0) this.setData({ factories: res.data });
    } catch (e) {}
  },
  async selectFactory(e) {
    const idx = e.detail.value;
    const f = this.data.factories[idx];
    this.setData({ selectedFactory: f.id, selectedFactoryIdx: idx, workshops: [], lines: [], equipment: [], selectedWorkshop: '', selectedLine: '', selectedEquipment: '', showProfile: false });
    try {
      const res = await api.getWorkshopsByFactory(f.id);
      if (res.code === 0) this.setData({ workshops: res.data });
    } catch (e) {}
  },
  async selectWorkshop(e) {
    const idx = e.detail.value;
    const w = this.data.workshops[idx];
    this.setData({ selectedWorkshop: w.id, selectedWorkshopIdx: idx, lines: [], equipment: [], selectedLine: '', selectedEquipment: '', showProfile: false });
    try {
      const res = await api.getLinesByWorkshop(w.id);
      if (res.code === 0) this.setData({ lines: res.data });
    } catch (e) {}
  },
  async selectLine(e) {
    const idx = e.detail.value;
    const l = this.data.lines[idx];
    this.setData({ selectedLine: l.id, selectedLineIdx: idx, equipment: [], selectedEquipment: '', showProfile: false });
    try {
      const res = await api.getEquipmentByLine(l.id);
      if (res.code === 0) this.setData({ equipment: res.data });
    } catch (e) {}
  },
  selectEquipment(e) {
    const idx = e.detail.value;
    const eq = this.data.equipment[idx];
    this.setData({ selectedEquipment: eq.id, selectedEquipmentIdx: idx, showProfile: false });
  },

  // ---- 统计周期 ----
  selectPeriod(e) {
    const idx = e.detail.value;
    this.setData({ periodIdx: idx, weekStart: this.data.periodVals[idx], showBreakdown: false }, () => {
      this.loadStats();
    });
  },

  // ---- 设备档案 ----
  async viewProfile() {
    if (!this.data.selectedEquipment) {
      wx.showToast({ title: '请先选择设备', icon: 'none' }); return;
    }
    try {
      wx.showLoading({ title: '加载中' });
      const res = await api.getFaultBreakdown('equipment_profile', this.data.selectedEquipment);
      wx.hideLoading();
      if (res.code === 0) {
        this.setData({ showProfile: true, profile: res.data, profileTab: 'maintenance' });
      }
    } catch (e) { wx.hideLoading(); wx.showToast({ title: '加载失败', icon: 'none' }); }
  },
  hideProfile() {
    this.setData({ showProfile: false });
  },
  switchProfileTab(e) {
    this.setData({ profileTab: e.currentTarget.dataset.tab });
  },

  // ---- 统计图表 ----
  async loadStats() {
    try {
      const res = await api.getStats(this.data.weekStart);
      if (res.code === 0) {
        this.setData({ stats: res.data, showBreakdown: false });
        this.drawCharts(res.data);
      }
    } catch (e) {}
  },

  drawCharts(stats) {
    // 使用 canvas 绘制简单图表（小程序端简化处理）
    // 在实际的小程序中应使用 ECharts for WeChat 或自定义 canvas 组件
    // 这里保留图表数据的加工，实际渲染由 WXML 数据驱动
    this.setData({ stats });
  },

  // ---- 下钻 ----
  async drillWorkshop(e) {
    const id = e.currentTarget.dataset.id;
    const name = e.currentTarget.dataset.name;
    try {
      const res = await api.getFaultBreakdown('workshop', id, this.data.weekStart);
      if (res.code === 0) {
        this.setData({
          showBreakdown: true,
          breakdownTitle: `车间：${name}`,
          breakdownData: res.data,
          breakdownType: 'workshop',
          breakdownParentId: id,
        });
      }
    } catch (e) {}
  },
  async drillLine(e) {
    const id = e.currentTarget.dataset.id;
    const name = e.currentTarget.dataset.name;
    try {
      const res = await api.getFaultBreakdown('line', id, this.data.weekStart);
      if (res.code === 0) {
        this.setData({
          showBreakdown: true,
          breakdownTitle: `产线：${name}`,
          breakdownData: res.data,
          breakdownType: 'line',
          breakdownParentId: id,
        });
      }
    } catch (e) {}
  },
  backBreakdown() {
    const { breakdownType } = this.data;
    if (breakdownType === 'line') {
      this.drillWorkshop({ currentTarget: { dataset: { id: this.data.breakdownParentId, name: '' } } });
    } else {
      this.setData({ showBreakdown: false, breakdownData: [] });
    }
  },
  // 红牌下钻
  async drillRedcard(e) {
    const { lineId, name } = e.currentTarget.dataset;
    try {
      const res = await api.getFaultBreakdown('redcard', lineId, this.data.weekStart);
      if (res.code === 0) {
        this.setData({
          showBreakdown: true,
          breakdownTitle: `红牌区域：${name}`,
          breakdownData: res.data,
          breakdownType: 'redcard',
        });
      }
    } catch (e) {}
  },
});
