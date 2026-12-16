const i18n = require('../../utils/i18n');
const api = require('../../utils/api');
const detailExtras = require('../../utils/detail-extras');

const RESULT_KEYS = ['pending', 'pass', 'fail', 'na'];

function resultLabels(lang) {
  return lang === 'en'
    ? ['Pending', 'Pass', 'Fail', 'N/A']
    : ['待检', '✅ 合格', '❌ 不合格', 'N/A'];
}

Page(Object.assign({}, detailExtras, {
  data: {
    L: i18n.labels(),
    id: '',
    task: null,
    loading: true,
    checkResults: [],
    resultOptions: resultLabels(i18n.getLang()),
  },

  onLoad(options) {
    if (!options.id) { wx.showToast({ title: '参数错误', icon: 'none' }); wx.navigateBack(); return; }
    this.setData({ id: options.id, resultOptions: resultLabels(i18n.getLang()) });
    this.loadDetail();
  },

  onShow() {
    this.setData({ L: i18n.labels(), resultOptions: resultLabels(i18n.getLang()) });
    i18n.applyNavTitle(this.route);
  },

  async loadDetail() {
    try {
      const res = await api.getInspectionDetail(this.data.id);
      if (res.code === 0) {
        const task = res.data || {};
        const labels = resultLabels(i18n.getLang());
        const source = (task.check_results && task.check_results.length)
          ? task.check_results
          : (task.check_items || []).map(item => ({
              id: item.id, content: item.content, standard: item.standard, result: 'pending', remark: '',
            }));
        const checkResults = source.map(item => {
          const idx = Math.max(0, RESULT_KEYS.indexOf(item.result || 'pending'));
          return Object.assign({}, item, {
            result: RESULT_KEYS[idx],
            resultIndex: idx,
            resultLabel: labels[idx],
            remark: item.remark || '',
          });
        });
        this.setData({ task, checkResults, loading: false });
      } else {
        wx.showToast({ title: res.msg || '加载失败', icon: 'none' });
      }
    } catch (e) { wx.showToast({ title: '加载失败', icon: 'none' }); }
  },

  setResult(e) {
    const index = Number(e.currentTarget.dataset.index);
    const field = e.currentTarget.dataset.field;
    const rows = [...this.data.checkResults];
    if (!rows[index]) return;
    if (field === 'result') {
      const idx = Number(e.detail.value);
      rows[index] = Object.assign({}, rows[index], {
        resultIndex: idx,
        result: RESULT_KEYS[idx] || 'pending',
        resultLabel: resultLabels(i18n.getLang())[idx] || '',
      });
    } else {
      rows[index] = Object.assign({}, rows[index], { [field]: e.detail.value });
    }
    this.setData({ checkResults: rows });
  },

  buildPayload() {
    return this.data.checkResults.map(r => ({
      id: r.id, content: r.content || '', standard: r.standard || '',
      result: r.result || 'pending', remark: r.remark || '',
    }));
  },

  async saveExecute() {
    try {
      const res = await api.inspectionExecute(this.data.id, {
        check_results: this.buildPayload(), action: 'in_progress',
      });
      if (res.code === 0) {
        wx.showToast({ title: i18n.labels().saveSuccess || '已保存', icon: 'success' });
        this.loadDetail();
      } else {
        wx.showToast({ title: res.msg || '保存失败', icon: 'none' });
      }
    } catch (e) { wx.showToast({ title: '保存失败', icon: 'none' }); }
  },

  async completeTask() {
    try {
      const res = await api.inspectionExecute(this.data.id, {
        check_results: this.buildPayload(), action: 'done',
      });
      if (res.code === 0) {
        wx.showToast({ title: '任务已完成', icon: 'success' });
        this.returnToMyTasks();
      } else {
        wx.showToast({ title: res.msg || '操作失败', icon: 'none' });
      }
    } catch (e) { wx.showToast({ title: '操作失败', icon: 'none' }); }
  },
}));
