// 我的 - 个人中心 & 后台管理
const api = require('../../utils/api');
const app = getApp();
const i18n = require('../../utils/i18n');

Page({
  data: {
    userInfo: null,
    taskSummary: null,
    profileVisible: false,
    showAdmin: false,
    currentTab: 'factory', // factory/workshop/line/equipment/user
    items: [],
    formVisible: false,
    formData: {},
    factoryOptions: [],
    workshopOptions: [],
    lineOptions: [],
    roleOptions: [],
    groupOptions: [],
    moduleDefs: [
      { key: 'my_tasks', label: '我收的任务', view: false, edit: false },
      { key: 'production', label: '生产任务', view: false, edit: false },
      { key: 'maintenance', label: '设备保养', view: false, edit: false },
      { key: 'inspection', label: '设备点检', view: false, edit: false },
      { key: 'repair', label: '设备维修', view: false, edit: false },
      { key: 'fives', label: '5S管理', view: false, edit: false },
      { key: 'redcard', label: '红牌任务', view: false, edit: false },
      { key: 'gamba', label: '巡线管理', view: false, edit: false },
      { key: 'data_review', label: '数据复盘', view: false, edit: false },
    ],
    groupPerms: {},
    lang: 'zh',
    L: i18n.labels(),
  },

  async onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);

    if (!app.isLoggedIn()) { wx.reLaunch({ url: '/pages/login/login' }); return; }
    let userInfo = app.globalData.userInfo;
    try {
      const res = await api.getUserInfo();
      if (res.code === 0) {
        userInfo = res.data;
        app.globalData.userInfo = userInfo;
      }
    } catch (e) {}
    const lang = (userInfo && userInfo.language) || app.globalData.lang || 'zh';
    this.setData({
      userInfo,
      taskSummary: userInfo ? userInfo.task_summary : null,
      showAdmin: !!(app.globalData.userInfo && app.globalData.userInfo.is_admin === true),
      lang,
      L: i18n.labels(lang),
    });
    if (this.data.showAdmin) this.loadAdminData();
  },

  async switchLanguage(e) {
    const lang = e.currentTarget.dataset.lang;
    try {
      const res = await api.setLanguage(lang);
      if (res.code === 0) {
        app.globalData.lang = lang;
        wx.setStorageSync('lang', lang);
        const ui = app.globalData.userInfo || {};
        ui.language = lang;
        app.globalData.userInfo = ui;
        this.setData({ lang, L: i18n.labels(lang) });
        if (app.applyLanguage) app.applyLanguage(lang);
        wx.setNavigationBarTitle({ title: i18n.labels(lang).me });
        wx.showToast({ title: lang === 'en' ? 'Switched to English' : '已切换为中文', icon: 'success' });
      }
    } catch (err) {
      wx.showToast({ title: '切换失败', icon: 'none' });
    }
  },

  // 任务模块入口
  switchTab(e) {
    const url = e.currentTarget.dataset.url;
    if (url) wx.navigateTo({ url });
  },

  goMyTasks() {
    wx.switchTab({ url: '/pages/my-tasks/my-tasks' });
  },

  hideForm() {
    this.setData({ formVisible: false });
  },

  showProfile() {
    this.setData({ profileVisible: true });
  },

  hideProfile() {
    this.setData({ profileVisible: false });
  },

  noop() {},

  // 后台管理标签切换
  switchAdminTab(e) {
    const tab = e.currentTarget.dataset.tab;
    this.setData({ currentTab: tab, formVisible: false }, () => this.loadAdminData());
  },

  // 加载后台数据
  async loadAdminData() {
    const { currentTab } = this.data;
    try {
      let res;
      switch (currentTab) {
        case 'factory': res = await api.getAdminFactories(); break;
        case 'workshop': res = await api.getAdminWorkshops(); break;
        case 'line': res = await api.getAdminLines(); break;
        case 'equipment': res = await api.getAdminEquipment(); break;
        case 'user': res = await api.getAdminUsers(); break;
        case 'group': res = await api.getAdminGroups(); break;
      }
      if (res && res.code === 0) this.setData({ items: res.data || [] });
      if (currentTab === 'user' || currentTab === 'group') {
        const g = await api.getAdminGroups();
        if (g && g.code === 0) {
          this.setData({
            groupOptions: g.data || [],
            formData: {
              ...this.data.formData,
              groupNames: (g.data || []).map(x => x.name),
            },
          });
        }
      }
    } catch (e) {}
  },

  // 编辑
  editItem(e) {
    const item = e.currentTarget.dataset.item;
    let perms = {};
    if (this.data.currentTab === 'group') {
      perms = item.permissions || {};
      if (typeof perms === 'string') {
        try { perms = JSON.parse(perms); } catch (err) { perms = {}; }
      }
    }
    const defs = this.data.moduleDefs.map(d => Object.assign({}, d, {
      view: !!(perms[d.key] && perms[d.key].indexOf('view') >= 0),
      edit: !!(perms[d.key] && perms[d.key].indexOf('edit') >= 0),
    }));
    this.setData({ formVisible: true, formData: { ...item }, groupPerms: perms, moduleDefs: defs });
  },

  // 新增
  addItem() {
    const defs = this.data.moduleDefs.map(d => Object.assign({}, d, { view: false, edit: false }));
    this.setData({ formVisible: true, formData: {}, groupPerms: {}, moduleDefs: defs });
  },

  toggleGroupPerm(e) {
    const { module, action } = e.currentTarget.dataset;
    const perms = { ...this.data.groupPerms };
    const cur = (perms[module] || []).slice();
    const idx = cur.indexOf(action);
    if (idx >= 0) cur.splice(idx, 1); else cur.push(action);
    if (cur.length) perms[module] = cur; else delete perms[module];
    const defs = this.data.moduleDefs.map(d => Object.assign({}, d, {
      view: !!(perms[d.key] && perms[d.key].indexOf('view') >= 0),
      edit: !!(perms[d.key] && perms[d.key].indexOf('edit') >= 0),
    }));
    this.setData({ groupPerms: perms, moduleDefs: defs });
  },

  onUserGroupChange(e) {
    const idx = Number(e.detail.value);
    const groups = this.data.groupOptions || [];
    const group = idx >= 0 ? groups[idx] : null;
    this.setData({ 'formData.user_group_id': group ? group.id : null, 'formData.user_group_name': group ? group.name : '' });
  },

  // 表单字段更新
  formUpdate(e) {
    const { field } = e.currentTarget.dataset;
    const val = e.detail.value;
    const fd = { ...this.data.formData };
    fd[field] = val;
    this.setData({ formData: fd });
  },

  // 保存
  async saveItem() {
    const { currentTab, formData } = this.data;
    let res;
    try {
      switch (currentTab) {
        case 'factory': res = await api.saveFactory(formData); break;
        case 'workshop': res = await api.saveWorkshop(formData); break;
        case 'line': res = await api.saveLine(formData); break;
        case 'equipment': res = await api.saveEquipment(formData); break;
        case 'user': res = await api.saveUser(formData); break;
        case 'group': res = await api.saveGroup({
          id: formData.id, name: formData.name, description: formData.description || '',
          permissions: this.data.groupPerms || {},
        }); break;
      }
      if (res && res.code === 0) {
        wx.showToast({ title: '保存成功', icon: 'success' });
        this.setData({ formVisible: false });
        this.loadAdminData();
      } else {
        wx.showToast({ title: res?.msg || '保存失败', icon: 'none' });
      }
    } catch (e) { wx.showToast({ title: '操作失败', icon: 'none' }); }
  },

  // 删除
  async deleteItem(e) {
    const { id } = e.currentTarget.dataset;
    wx.showModal({
      title: '确认删除', content: '确定要删除该记录吗？',
      success: async (sm) => {
        if (!sm.confirm) return;
        let res;
        try {
          const { currentTab } = this.data;
          switch (currentTab) {
            case 'factory': res = await api.deleteFactory(id); break;
            case 'workshop': res = await api.deleteWorkshop(id); break;
            case 'line': res = await api.deleteLine(id); break;
            case 'equipment': res = await api.deleteEquipment(id); break;
            case 'user': res = await api.deleteUser(id); break;
            case 'group': res = await api.deleteGroup(id); break;
          }
          if (res && res.code === 0) {
            wx.showToast({ title: '已删除', icon: 'success' });
            this.loadAdminData();
          } else {
            wx.showToast({ title: res?.msg || '删除失败', icon: 'none' });
          }
        } catch (e) { wx.showToast({ title: '操作失败', icon: 'none' }); }
      }
    });
  },

  // 退出登录
  logout() {
    wx.showModal({
      title: '退出登录', content: '确定退出当前账号？',
      success: (sm) => {
        if (sm.confirm) {
          app.clearLogin();
          wx.reLaunch({ url: '/pages/login/login' });
        }
      }
    });
  },
});
