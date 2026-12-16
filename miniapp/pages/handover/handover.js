const i18n = require('../../utils/i18n');
const STORAGE_KEY = 'handover_records';

Page({
  data: {
    L: i18n.labels(),
    shifts: ['早班', '中班', '夜班'],
    shiftIndex: 0,
    line: '',
    handoverItems: '',
    pendingItems: '',
    records: [],
  },

  onLoad() {
    this.loadRecords();
  },

  loadRecords() {
    try {
      const records = wx.getStorageSync(STORAGE_KEY) || [];
      this.setData({ records });
    } catch (e) {
      this.setData({ records: [] });
    }
  },

  onShiftChange(e) {
    this.setData({ shiftIndex: Number(e.detail.value) });
  },

  onFieldInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ [field]: e.detail.value });
  },

  submit() {
    const { shifts, shiftIndex, line, handoverItems, pendingItems } = this.data;
    if (!handoverItems.trim() && !pendingItems.trim()) {
      wx.showToast({ title: '请填写交接或待跟进事项', icon: 'none' });
      return;
    }
    const now = new Date();
    const pad = (n) => String(n).padStart(2, '0');
    const record = {
      id: now.getTime(),
      shift: shifts[shiftIndex],
      line: line.trim(),
      handoverItems: handoverItems.trim(),
      pendingItems: pendingItems.trim(),
      createdAt: now.getFullYear() + '-' + pad(now.getMonth() + 1) + '-' + pad(now.getDate()) + ' ' + pad(now.getHours()) + ':' + pad(now.getMinutes()),
    };
    const records = [record].concat(this.data.records).slice(0, 50);
    wx.setStorageSync(STORAGE_KEY, records);
    this.setData({ records, line: '', handoverItems: '', pendingItems: '' });
    wx.showToast({ title: '交接记录已保存', icon: 'success' });
  },

  clearRecords() {
    wx.showModal({
      title: '确认清空',
      content: '清空本机保存的所有交接班记录？',
      success: (res) => {
        if (res.confirm) {
          wx.removeStorageSync(STORAGE_KEY);
          this.setData({ records: [] });
        }
      },
    });
  },

  onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);
  },
});
