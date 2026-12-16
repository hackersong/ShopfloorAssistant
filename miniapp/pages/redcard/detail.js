const i18n = require('../../utils/i18n');
const api = require('../../utils/api');
const detailExtras = require('../../utils/detail-extras');

Page(Object.assign({}, detailExtras, {
  data: { L: i18n.labels(), id: '', task: null, loading: true, solution: '' },
  onLoad(options) {
    if (!options.id) { wx.showToast({title:'参数错误',icon:'none'}); wx.navigateBack(); return; }
    this.setData({ id: options.id }); this.loadDetail();
  },
  async loadDetail() {
    try {
      const res = await api.getRedcardDetail(this.data.id);
      if (res.code === 0) this.setData({ task: res.data, loading: false });
    } catch (e) { wx.showToast({ title: '加载失败', icon: 'none' }); }
  },
  onSolutionInput(e) { this.setData({ solution: e.detail.value }); },
  async doAction(e) {
    const action = e.currentTarget.dataset.action;
    const payload = { action };
    if (action === 'resolve' || action === 'close') payload.resolution_detail = this.data.solution;
    try {
      const res = await api.redcardUpdateStatus(this.data.id, payload);
      if (res.code === 0) {
        wx.showToast({ title: '操作成功', icon: 'success' });
        if (action === 'resolve' || action === 'close') {
          this.returnToMyTasks();
        } else {
          this.loadDetail();
        }
      }
    } catch (e) { wx.showToast({ title: '操作失败', icon: 'none' }); }
  },

  onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);
  },
}));
