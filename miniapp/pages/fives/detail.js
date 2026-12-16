const api = require('../../utils/api');
const detailExtras = require('../../utils/detail-extras');
const i18n = require('../../utils/i18n');

const RESULT_KEYS = ['pending', 'pass', 'fail', 'na'];

function resultLabels(lang) {
  return lang === 'en'
    ? ['Pending', 'Pass', 'Fail', 'N/A']
    : ['待检查', '合格', '不合格', '不适用'];
}

Page(Object.assign({}, detailExtras, {
  data: {
    id: '',
    task: null,
    loading: true,
    checkResults: [],
    resultOptions: resultLabels(i18n.getLang()),
    L: i18n.labels(),
  },

  onLoad(options) {
    if (!options.id) { wx.showToast({ title: '参数错误', icon: 'none' }); wx.navigateBack(); return; }
    this.setData({ id: options.id, L: i18n.labels(), resultOptions: resultLabels(i18n.getLang()) });
    this.loadDetail();
  },

  onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);

    this.setData({ L: i18n.labels(), resultOptions: resultLabels(i18n.getLang()) });
  },

  async loadDetail() {
    try {
      const res = await api.getFivesDetail(this.data.id);
      if (res.code === 0) {
        const task = res.data || {};
        const labels = resultLabels(i18n.getLang());
        const checkResults = (task.check_results || []).map(r => {
          const idx = Math.max(0, RESULT_KEYS.indexOf(r.result || 'pending'));
          return Object.assign({}, r, {
            result: RESULT_KEYS[idx],
            resultIndex: idx,
            resultLabel: labels[idx],
            remark: r.remark || '',
          });
        });
        this.setData({ task, checkResults, loading: false });
      } else {
        wx.showToast({ title: res.msg || '加载失败', icon: 'none' });
      }
    } catch (e) { wx.showToast({ title: '加载失败', icon: 'none' }); }
  },

  onResultChange(e) {
    const index = Number(e.currentTarget.dataset.index);
    const idx = Number(e.detail.value);
    const labels = resultLabels(i18n.getLang());
    const rows = [...this.data.checkResults];
    if (!rows[index]) return;
    rows[index].resultIndex = idx;
    rows[index].result = RESULT_KEYS[idx];
    rows[index].resultLabel = labels[idx];
    this.setData({ checkResults: rows });
  },

  onRemarkInput(e) {
    const index = Number(e.currentTarget.dataset.index);
    const rows = [...this.data.checkResults];
    if (!rows[index]) return;
    rows[index].remark = e.detail.value;
    this.setData({ checkResults: rows });
  },

  buildPayload() {
    return this.data.checkResults.map((r, idx) => ({
      id: r.id,
      content: r.content || '',
      standard: r.standard || '',
      result: RESULT_KEYS[r.resultIndex !== undefined ? r.resultIndex : idx] || RESULT_KEYS[0],
      remark: r.remark || '',
    }));
  },

  async submitAction(action) {
    try {
      const res = await api.fivesUpdateStatus(this.data.id, {
        action,
        check_results: this.buildPayload(),
      });
      if (res.code === 0) {
        const L = i18n.labels();
        const msg = action === 'done' ? (L.completeSuccess || '已完成') : (L.saveSuccess || '已保存');
        wx.showToast({ title: msg, icon: 'success' });
        if (action === 'done') {
          this.returnToMyTasks();
        } else {
          this.loadDetail();
        }
      } else {
        wx.showToast({ title: res.msg || '操作失败', icon: 'none' });
      }
    } catch (e) { wx.showToast({ title: (e && e.message) || '操作失败', icon: 'none' }); }
  },

  saveCheck() { this.submitAction('save'); },
  startCheck() { this.submitAction('in_progress'); },
  completeCheck() { this.submitAction('done'); },

  doAction(e) {
    const action = e.currentTarget.dataset.action;
    if (action === 'done') return this.completeCheck();
    if (action === 'in_progress') return this.startCheck();
    return this.submitAction(action || 'save');
  },
}));
