// 我收的任务
const api = require('../../utils/api');
const app = getApp();
const i18n = require('../../utils/i18n');

const BASE_TABS = [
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
  production: '📦', maintenance: '🔧', inspection: '🔍', repair: '🛠',
  fives: '📋', redcard: '🔴', gamba: '🚶',
};
const TASK_NAMES = {
  production: '生产', maintenance: '保养', inspection: '点检', repair: '维修',
  fives: '5S', redcard: '红牌', gamba: '巡线',
};

Page({
  data: {
    tabs: BASE_TABS,
    activeTab: 'pending',
    typeTabs: TYPE_TABS,
    activeType: 'all',
    tasks: [],
    loading: false,
    searchKey: '',
    allTasks: [],
    allowedTypes: [],
    teamMode: false,
    teamMembers: [],
    L: i18n.labels(),
  },

  onLoad(options) {
    if (options && options.tab) {
      this.setData({ activeTab: options.tab });
    }
  },

  async onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);

    if (!app.isLoggedIn()) {
      wx.reLaunch({ url: '/pages/login/login' });
      return;
    }
    const L = i18n.labels();
    this.setData({ L });
    wx.setNavigationBarTitle({ title: L.myTasks });
    await this.loadUserAndTabs();
    const preferred = app.globalData.defaultTaskTab;
    if (preferred) {
      app.globalData.defaultTaskTab = '';
      this.setData({ activeTab: preferred, searchKey: '' });
    }
    this.loadTasks();
  },

  async loadUserAndTabs() {
    let ui = app.globalData.userInfo;
    try {
      const res = await api.getUserInfo();
      if (res && res.code === 0) {
        ui = res.data;
        app.globalData.userInfo = ui;
      }
    } catch (e) {}
    const L = this.data.L || i18n.labels();
    const typeDefs = [
      ['production', L.production], ['maintenance', L.maintenance],
      ['inspection', L.inspection], ['repair', L.repair],
      ['fives', L.fives], ['redcard', L.redcard], ['gamba', L.gamba],
    ];
    const allowed = ui && Array.isArray(ui.task_types) ? ui.task_types : typeDefs.map(x => x[0]);
    const typeTabs = [{ key: 'all', label: L.all }]
      .concat(typeDefs.filter(x => allowed.indexOf(x[0]) >= 0).map(x => ({
        key: x[0],
        label: (x[0] === 'repair' && ui && ui.acceptance_only) ? L.repairAcceptance : x[1],
      })));
    const tabs = [
      { key: 'pending', label: L.pending },
      { key: 'in_progress', label: L.inProgress },
      { key: 'resolved', label: L.resolved },
    ];
    if (ui && ui.is_team_leader) tabs.push({ key: 'assign', label: L.taskAssign });
    if (ui && ui.is_team_member) tabs.push({ key: 'available', label: L.available });
    let activeTab = this.data.activeTab;
    if (!tabs.some(t => t.key === activeTab)) activeTab = 'pending';
    const allowedTypes = typeDefs.map(x => x[0]).filter(k => allowed.indexOf(k) >= 0);
    if (activeTab === 'assign' || activeTab === 'available') return this.setData({ tabs, typeTabs, activeTab, allowedTypes });
    this.setData({ tabs, typeTabs, activeTab, allowedTypes });
  },

  async loadTasks() {
    const tab = this.data.activeTab;
    const teamMode = tab === 'assign' || tab === 'available';
    this.setData({ loading: true, teamMode });
    try {
      if (teamMode) {
        const res = await api.getTeamTasks(tab);
        const tasks = (res.data?.tasks || []).map(t => ({
          ...t,
          icon: TASK_ICONS[t.type] || '📌',
          typeName: (t.type === 'repair' && app.globalData.userInfo && app.globalData.userInfo.acceptance_only)
            ? (this.data.L && this.data.L.repairAcceptance)
            : ((this.data.L && this.data.L[t.type]) || TASK_NAMES[t.type] || t.type),
          label: t.status_label || t.status,
        }));
        this.setData({
          allTasks: tasks,
          teamMembers: res.data?.members || [],
          loading: false,
        }, () => this.applyFilters());
      } else {
        const res = await api.getMyTasks(tab);
        const tasks = (res.data?.tasks || []).map(t => ({
          ...t,
          uid: t.uid || `${t.type}-${t.id}`,
          icon: TASK_ICONS[t.type] || '📌',
          typeName: (t.type === 'repair' && app.globalData.userInfo && app.globalData.userInfo.acceptance_only)
            ? (this.data.L && this.data.L.repairAcceptance)
            : ((this.data.L && this.data.L[t.type]) || TASK_NAMES[t.type] || t.type),
        }));
        this.setData({ allTasks: tasks, loading: false }, () => this.applyFilters());
      }
    } catch (e) {
      this.setData({ loading: false });
    }
  },

  applyFilters() {
    const { allTasks, activeType, searchKey, teamMode, allowedTypes } = this.data;
    let list = allTasks;
    if (allowedTypes && allowedTypes.length) {
      list = list.filter(t => allowedTypes.indexOf(t.type) >= 0);
    }
    if (activeType !== 'all') {
      list = list.filter(t => t.type === activeType);
    }
    const key = (searchKey || '').toLowerCase();
    if (key) {
      list = list.filter(t =>
        (t.title || '').toLowerCase().includes(key) ||
        (t.workshop || '').toLowerCase().includes(key) ||
        (t.line || '').toLowerCase().includes(key) ||
        (t.equipment || '').toLowerCase().includes(key) ||
        (t.typeName || '').toLowerCase().includes(key) ||
        (t.assigned_name || '').toLowerCase().includes(key) ||
        (t.suggested_name || '').toLowerCase().includes(key)
      );
    }
    this.setData({ tasks: list });
  },

  switchType(e) {
    this.setData({ activeType: e.currentTarget.dataset.type }, () => this.applyFilters());
  },

  switchTab(e) {
    const tab = e.currentTarget.dataset.tab;
    this.setData({ activeTab: tab, searchKey: '', activeType: 'all' }, () => this.loadTasks());
  },

  onSearch(e) {
    this.setData({ searchKey: e.detail.value.toLowerCase() }, () => this.applyFilters());
  },

  goDetail(e) {
    const { id, type } = e.currentTarget.dataset;
    wx.navigateTo({ url: `/pages/${type}/detail?id=${id}` });
  },

  openAssign(e) {
    const index = Number(e.currentTarget.dataset.index);
    const task = this.data.tasks[index];
    const allMembers = this.data.teamMembers || [];
    const ui = app.globalData.userInfo || {};
    const members = allMembers.filter(m => {
      if (m.id === ui.user_id) return false;
      if (Array.isArray(m.task_types) && m.task_types.length && m.task_types.indexOf(task.type) < 0) return false;
      if (task.assigned_group && m.group_id !== task.assigned_group) return false;
      return true;
    });
    if (!members.length) {
      wx.showToast({ title: '本班组暂无可分配成员', icon: 'none' });
      return;
    }
    wx.showActionSheet({
      itemList: members.map(m => m.name + (m.username ? '（' + m.username + '）' : '')),
      success: async (res) => {
        const member = members[res.tapIndex];
        if (!member) return;
        try {
          const r = await api.teamAssign({ task_type: task.type, task_id: task.id, assignee_id: member.id });
          if (r.code === 0) {
            wx.showToast({ title: '分活成功', icon: 'success' });
            this.loadTasks();
          } else {
            wx.showToast({ title: r.msg || '分活失败', icon: 'none' });
          }
        } catch (err) {
          wx.showToast({ title: '分活失败', icon: 'none' });
        }
      },
    });
  },

  async claimTask(e) {
    const index = Number(e.currentTarget.dataset.index);
    const task = this.data.tasks[index];
    try {
      const r = await api.teamClaim({ task_type: task.type, task_id: task.id });
      if (r.code === 0) {
        wx.showToast({ title: '接单成功', icon: 'success' });
        this.setData({ activeTab: 'pending', searchKey: '', activeType: 'all' }, () => this.loadTasks());
      } else {
        wx.showToast({ title: r.msg || '接单失败', icon: 'none' });
      }
    } catch (err) {
      wx.showToast({ title: '接单失败', icon: 'none' });
    }
  },

  getStatusClass(status) {
    if (['done', 'resolved', 'passed'].includes(status)) return 'badge-done';
    if (status === 'pending') return 'badge-pending';
    return 'badge-progress';
  },
});
