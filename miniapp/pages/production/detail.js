const i18n = require('../../utils/i18n');
const api = require('../../utils/api');
const detailExtras = require('../../utils/detail-extras');
const app = getApp();

Page(Object.assign({}, detailExtras, {
  data: {
    L: i18n.labels(),
    id: '',
    task: null,
    loading: true,
    canEdit: false,
  },

  onLoad(options) {
    if (!options.id) { wx.showToast({title:'参数错误',icon:'none'}); wx.navigateBack(); return; }
    this.setData({ id: options.id });
    this.loadDetail();
  },

  async loadDetail() {
    try {
      const res = await api.getProductionDetail(this.data.id);
      if (res.code === 0) {
        this.setData({ task: res.data, loading: false });
      }
    } catch (e) {
      wx.showToast({ title: '加载失败', icon: 'none' });
    }
  },

  async changeStatus(e) {
    const status = e.currentTarget.dataset.status;
    let body = { status };
    if (status === 'done') {
      // 可以让用户输入实际产量等
    }
    try {
      const res = await api.productionUpdateStatus(this.data.id, body);
      if (res.code === 0) {
        wx.showToast({ title: '操作成功', icon: 'success' });
        if (status === 'done') {
          this.returnToMyTasks();
        } else {
          this.loadDetail();
        }
      } else {
        wx.showToast({ title: res.msg || '操作失败', icon: 'none' });
      }
    } catch (e) {
      wx.showToast({ title: '操作失败', icon: 'none' });
    }
  },

  onShow() {
    this.setData({ L: i18n.labels() });
    i18n.applyNavTitle(this.route);
  },
}));
