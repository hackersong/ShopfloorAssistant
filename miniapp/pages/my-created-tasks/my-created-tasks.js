const api = require('../../utils/api');
const app = getApp();
const i18n = require('../../utils/i18n');

const TABS = [
  { key: 'pending', label: '待执行' },
  { key: 'in_progress', label: '进行中' },
  { key: 'resolved', label: '已解决' },
];

const TYPE_TABS = [
  { key: 'all', label: '全部' },
  { key: 'production', label: '生产' },
  { key: 'maintenance', label: '保养' },
  { key: 'inspection', label: '点检' },
  { key: 'repair', label: '维修' },
  { key: 'fives', label: '5S' },
  { key: 'redcard', label: '红牌' },
  { key: 'gamba', label: '巡线' },
];

const TASK_ICONS = {
  production: '📦', maintenance: '🔧', inspection: '🔍',
  repair: '🛠', fives: '📋', redcard: '🔴', gamba: '🚶',
};

const TASK_NAMES = {
  production: '生产', maintenance: '保养', inspection: '点检',
  repair: '维修', fives: '5S', redcard: '红牌', gamba: '巡线',
};

Page({
  data: {
    tabs: TABS,
    activeTab: 'pending',
    typeTabs: TYPE_TABS,
    activeType: 'all',
    tasks: [],
    L: i18n.labels(),
    allTasks: [],
    loading: false,
    searchKey: '',
  },

  onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);

    const lang = app.globalData.lang || 'zh';
    const L = i18n.labels(lang);
    const tabs = [
      { key: 'pending', label: L.pending },
      { key: 'in_progress', label: L.inProgress },
      { key: 'resolved', label: L.resolved },
    ];
    const typeTabs = [
      { key: 'all', label: L.all }, { key: 'production', label: L.production },
      { key: 'maintenance', label: L.maintenance }, { key: 'inspection', label: L.inspection },
      { key: 'repair', label: L.repair }, { key: 'fives', label: L.fives },
      { key: 'redcard', label: L.redcard }, { key: 'gamba', label: L.gamba },
    ];
    this.setData({ L, tabs, typeTabs });
    wx.setNavigationBarTitle({ title: L.myCreated });
    if (!app.isLoggedIn()) {
      wx.reLaunch({ url: '/pages/login/login' });
      return;
    }
    const preferred = app.globalData.defaultTaskTab;
    if (preferred) {
      app.globalData.defaultTaskTab = '';
      this.setData({ activeTab: preferred, searchKey: '' });
    }
    this.loadTasks();
  },

  async loadTasks() {
    this.setData({ loading: true });
    try {
      const res = await api.getCreatedTasks(this.data.activeTab);
      const tasks = (res.data?.tasks || []).map(t => ({
        ...t,
        uid: t.uid || `${t.type}-${t.id}`,
        icon: TASK_ICONS[t.type] || '📌',
        typeName: (this.data.L && (this.data.L[t.type] || this.data.L[t.type])) || TASK_NAMES[t.type] || t.type,
      }));
      this.setData({ allTasks: tasks, loading: false }, () => this.applyFilters());
    } catch (e) {
      this.setData({ loading: false });
    }
  },

  applyFilters() {
    const { allTasks, activeType, searchKey } = this.data;
    let list = allTasks;
    if (activeType !== 'all') list = list.filter(t => t.type === activeType);
    const key = (searchKey || '').toLowerCase();
    if (key) {
      list = list.filter(t =>
        (t.title || '').toLowerCase().includes(key) ||
        (t.workshop || '').toLowerCase().includes(key) ||
        (t.equipment || '').toLowerCase().includes(key) ||
        (t.typeName || '').toLowerCase().includes(key)
      );
    }
    this.setData({ tasks: list });
  },

  switchTab(e) {
    this.setData({ activeTab: e.currentTarget.dataset.tab, searchKey: '' }, () => this.loadTasks());
  },

  switchType(e) {
    this.setData({ activeType: e.currentTarget.dataset.type }, () => this.applyFilters());
  },

  onSearch(e) {
    this.setData({ searchKey: e.detail.value.toLowerCase() }, () => this.applyFilters());
  },

  goDetail(e) {
    const { id, type } = e.currentTarget.dataset;
    wx.navigateTo({ url: `/pages/${type}/detail?id=${id}` });
  },

  deleteTask(e) {
    const { id, type, title } = e.currentTarget.dataset;
    wx.showModal({
      title: '删除任务',
      content: `确认删除「${title || '该任务'}」？删除后不可恢复。`,
      success: async (res) => {
        if (!res.confirm) return;
        try {
          const r = await api.deleteTask(type, Number(id));
          if (r.code === 0) {
            wx.showToast({ title: '已删除', icon: 'success' });
            this.loadTasks();
          } else {
            wx.showToast({ title: r.msg || '删除失败', icon: 'none' });
          }
        } catch (err) {
          wx.showToast({ title: '删除失败', icon: 'none' });
        }
      },
    });
  },

  goCreate() {
    wx.switchTab({ url: '/pages/dispatch/dispatch' });
  },
});
