const api = require('../../utils/api');
const detailExtras = require('../../utils/detail-extras');
const i18n = require('../../utils/i18n');

const RESULT_LABELS = { pending: '待检查', pass: '符合', fail: '不符合', na: '不适用' };
const RESULT_KEYS = ['pending', 'pass', 'fail', 'na'];

Page(Object.assign({}, detailExtras, {
  data: {
    task: { checklist: [], findings: [] },
    resultOptions: ['待检查', '符合', '不符合', '不适用'],
    finding: '',
    users: [],
    userNames: ['暂不指定建议跟进人'],
    userIndex: 0,
    severityOptions: ['一般', '重要', '紧急'],
    severityKeys: ['low', 'medium', 'high'],
    severityIndex: 0,
    dueDate: '',
    L: i18n.labels(),
  },
  onLoad(options) {
    this.taskId = options.id;
    this.setData({ L: i18n.labels() });
    this.load();
    this.loadUsers();
  },
  async loadUsers() {
    try {
      const res = await api.getAssigneeUsers();
      if (res.code === 0) {
        const users = res.data || [];
        this.setData({
          users,
          userNames: ['暂不指定建议跟进人'].concat(users.map(u => u.name || u.username)),
          userIndex: 0,
        });
      }
    } catch (e) {}
  },
  async load() {
    try {
      const res = await api.getGambaDetail(this.taskId);
      if (res.code === 0) {
        const task = res.data || {};
        task.checklist = (task.checklist || []).map(i => Object.assign({}, i, {
          resultIndex: Math.max(0, RESULT_KEYS.indexOf(i.result)),
          resultLabel: RESULT_LABELS[i.result] || '待检查',
        }));
        task.findings = (task.findings || []).map(f => Object.assign({}, f, {
          status_label: f.status_label || f.status,
        }));
        this.setData({ task });
      } else {
        wx.showToast({ title: res.msg || '加载失败', icon: 'none' });
      }
    } catch (e) { wx.showToast({ title: '加载失败', icon: 'none' }); }
  },
  onResultChange(e) {
    const idx = Number(e.detail.value);
    const id = String(e.currentTarget.dataset.id);
    const checklist = (this.data.task.checklist || []).map(i => String(i.id) === id ? Object.assign({}, i, {
      resultIndex: idx, resultLabel: RESULT_LABELS[RESULT_KEYS[idx]],
    }) : i);
    this.setData({ 'task.checklist': checklist });
  },
  async saveChecklist() {
    const checklist = (this.data.task && this.data.task.checklist) || [];
    if (!checklist.length) {
      wx.showToast({ title: '检查清单为空', icon: 'none' });
      return;
    }
    const results = {};
    checklist.forEach(i => {
      const idx = i.resultIndex !== undefined ? i.resultIndex : Math.max(0, RESULT_KEYS.indexOf(i.result || 'pending'));
      results[String(i.id)] = RESULT_KEYS[idx];
    });
    try {
      const res = await api.gambaAction(this.taskId, { action: 'save_checklist', results });
      if (res.code === 0) {
        wx.showToast({ title: (i18n.labels().saveSuccess || res.msg || '已保存'), icon: 'success' });
        this.load();
      } else {
        wx.showToast({ title: res.msg || '保存失败', icon: 'none' });
      }
    } catch (e) { wx.showToast({ title: (e && e.message) || '保存失败', icon: 'none' }); }
  },
  onFindingInput(e) { this.setData({ finding: e.detail.value }); },
  onSeverityChange(e) { this.setData({ severityIndex: Number(e.detail.value) }); },
  onUserChange(e) { this.setData({ userIndex: Number(e.detail.value) }); },
  onDueDateChange(e) { this.setData({ dueDate: e.detail.value }); },
  async addFinding() {
    if (!this.data.finding.trim()) {
      wx.showToast({ title: '请输入问题描述', icon: 'none' });
      return;
    }
    const payload = {
      action: 'add_finding',
      description: this.data.finding.trim(),
      severity: this.data.severityKeys[this.data.severityIndex] || 'low',
      due_date: this.data.dueDate || undefined,
    };
    if (this.data.userIndex > 0) {
      payload.assigned_to = this.data.users[this.data.userIndex - 1].id;
    }
    try {
      const res = await api.gambaAction(this.taskId, payload);
      if (res.code === 0) {
        wx.showToast({ title: '已登记', icon: 'success' });
        this.setData({ finding: '', userIndex: 0, dueDate: '', severityIndex: 0 });
        this.load();
      } else {
        wx.showToast({ title: res.msg || '登记失败', icon: 'none' });
      }
    } catch (e) { wx.showToast({ title: (e && e.message) || '登记失败', icon: 'none' }); }
  },
  async complete() {
    try {
      const res = await api.gambaAction(this.taskId, { action: 'complete' });
      if (res.code === 0) {
        wx.showToast({ title: res.msg || '已完成', icon: 'success' });
        this.returnToMyTasks();
      } else {
        wx.showToast({ title: res.msg || '操作失败', icon: 'none' });
      }
    } catch (e) { wx.showToast({ title: (e && e.message) || '操作失败', icon: 'none' }); }
  },

  onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);
  },
}));
