const api = require('../../utils/api');
const detailExtras = require('../../utils/detail-extras');
const i18n = require('../../utils/i18n');

Page(Object.assign({}, detailExtras, {
  data: {
    id: '', task: null, loading: true,
    showAction: false,
    solution: '',
    consumedParts: '',
    scoreOptions: ['0', '1', '2', '3', '4', '5'],
    scoreIndex: 5,
    L: i18n.labels(),
  },

  onLoad(options) {
    if (!options.id) { wx.showToast({ title: '参数错误', icon: 'none' }); wx.navigateBack(); return; }
    this.setData({ id: options.id });
    this.loadDetail();
  },

  async loadDetail() {
    try {
      const res = await api.getRepairDetail(this.data.id);
      if (res.code === 0) this.setData({ task: res.data, loading: false });
    } catch (e) { wx.showToast({ title: '加载失败', icon: 'none' }); }
  },

  toggleAction() { this.setData({ showAction: !this.data.showAction }); },
  onSolutionInput(e) { this.setData({ solution: e.detail.value }); },
  onPartsInput(e) { this.setData({ consumedParts: e.detail.value }); },
  onScoreChange(e) { this.setData({ scoreIndex: Number(e.detail.value) }); },

  async doAction(e) {
    const action = e.currentTarget.dataset.action;
    try {
      const res = await api.repairAction(this.data.id, { action });
      if (res.code === 0) {
        wx.showToast({ title: '操作成功', icon: 'success' });
        this.setData({ showAction: false });
        this.loadDetail();
      } else {
        wx.showToast({ title: res.msg || '操作失败', icon: 'none' });
      }
    } catch (e) { wx.showToast({ title: (e && e.message) || '操作失败', icon: 'none' }); }
  },

  async submitAcceptance() {
    const solution = (this.data.solution || '').trim();
    const consumedParts = (this.data.consumedParts || '').trim();
    if (!solution) { wx.showToast({ title: '请填写解决方案', icon: 'none' }); return; }
    if (!consumedParts) { wx.showToast({ title: '请填写消耗备件，没有请填“无”', icon: 'none' }); return; }
    try {
      const res = await api.repairAction(this.data.id, {
        action: 'submit_acceptance',
        solution,
        consumed_parts: consumedParts,
      });
      if (res.code === 0) {
        wx.showToast({ title: '已提交验收', icon: 'success' });
        this.returnToMyTasks();
      } else {
        wx.showToast({ title: res.msg || '提交失败', icon: 'none' });
      }
    } catch (e) { wx.showToast({ title: (e && e.message) || '提交失败', icon: 'none' }); }
  },

  async judge(e) {
    const result = e.currentTarget.dataset.result;
    const score = Number(this.data.scoreOptions[this.data.scoreIndex]);
    try {
      const res = await api.repairAction(this.data.id, {
        action: result === 'passed' ? 'pass' : 'reject',
        acceptance_result: result,
        score,
      });
      if (res.code === 0) {
        wx.showToast({ title: res.msg || '已提交', icon: 'success' });
        if (result === 'passed') {
          this.returnToMyTasks();
        } else {
          this.loadDetail();
        }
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
