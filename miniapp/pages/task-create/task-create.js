const api = require('../../utils/api');
const app = getApp();
const i18n = require('../../utils/i18n');

const TYPE_META = {
  production: { title: '生产任务', list: '/pages/production/list' },
  maintenance: { title: '设备保养', list: '/pages/maintenance/list' },
  inspection: { title: '设备点检', list: '/pages/inspection/list' },
  repair: { title: '设备维修', list: '/pages/repair/list' },
  fives: { title: '5S 管理', list: '/pages/fives/list' },
  redcard: { title: '红牌任务', list: '/pages/redcard/list' },
  gamba: { title: '巡线管理', list: '/pages/gamba/list' },
};

const FREQUENCY_OPTIONS = {
  maintenance: [['daily', '每日'], ['weekly', '每周'], ['biweekly', '每两周'], ['monthly', '每月'], ['quarterly', '每季度'], ['semiyearly', '每半年'], ['yearly', '每年']],
  inspection: [['daily', '每日'], ['weekly', '每周'], ['monthly', '每月'], ['quarterly', '每季度'], ['yearly', '每年']],
  fives: [['daily', '每日'], ['weekly', '每周'], ['monthly', '每月']],
};

const RESULT_LABELS = ['待检查', '合格', '不合格', '不适用'];
const RESULT_KEYS = ['pending', 'pass', 'fail', 'na'];
let rowSeq = 0;
function newChecklistRow() {
  rowSeq += 1;
  return { _key: 'row_' + rowSeq, content: '', standard: '', result: 'pending', resultLabel: '待检查', resultIndex: 0 };
}

Page({
  data: {
    type: '',
    typeTitle: '',
    factories: [],
    factoryNames: [],
    factoryIndex: -1,
    workshops: [],
    workshopNames: [],
    workshopIndex: -1,
    lines: [],
    lineNames: [],
    lineIndex: -1,
    equipment: [],
    equipmentNames: [],
    equipmentIndex: -1,
    frequencies: [],
    frequencyIndex: 0,
    groups: [],
    groupNames: [],
    groupIndex: 0,
    users: [],
    userNames: [],
    userIndex: 0,
    resultOptions: RESULT_LABELS,
    checklistRows: [newChecklistRow()],
    mediaFiles: [],
    submitting: false,
    L: i18n.labels(),
    form: {
      date: '',
      product_name: '',
      planned_quantity: '',
      start_date: '',
      end_date: '',
      execution_time: '08:00',
      fault_description: '',
      possible_cause: '',
      contact_name: '',
      contact_phone: '',
      estimated_duration: '',
      problem_description: '',
      title: '',
      route: '',
    },
  },

  async onLoad(options) {
    const type = options.type || '';
    const meta = TYPE_META[type];
    if (!meta) {
      wx.showToast({ title: '未知任务类型', icon: 'none' });
      return;
    }
    const today = this._today();
    const lang = i18n.getLang();
    const L = i18n.labels();
    const opts = FREQUENCY_OPTIONS[type] || [];
    this.frequencyValues = opts.map(x => x[0]);
    const frequencies = opts.map(x => i18n.translateText(x[1], lang));
    const defaultIndex = type === 'maintenance' ? 3 : 0;
    const typeTitle = i18n.translateText(meta.title, lang);
    const resultOptions = RESULT_LABELS.map(x => i18n.translateText(x, lang));
    const rows = (this.data.checklistRows || []).map(r => Object.assign({}, r, {
      resultLabel: resultOptions[r.resultIndex] || resultOptions[0],
    }));
    this.setData({
      type,
      typeTitle,
      frequencies,
      frequencyIndex: defaultIndex,
      resultOptions,
      checklistRows: rows,
      L,
      'form.date': today,
      'form.start_date': today,
    });
    wx.setNavigationBarTitle({ title: (L.newTask || '发起新任务') + ' · ' + typeTitle });
    await this.loadSelectData();
  },

  _today() {
    const d = new Date();
    const m = String(d.getMonth() + 1).padStart(2, '0');
    const day = String(d.getDate()).padStart(2, '0');
    return d.getFullYear() + '-' + m + '-' + day;
  },

  async loadSelectData() {
    try {
      const res = await api.getEquipmentSelectData();
      const factories = (res && res.code === 0 && Array.isArray(res.data)) ? res.data : [];
      this.allFactories = factories;
      this.setData({
        factories,
        factoryNames: factories.map((f) => f.name),
      });
      if (factories.length > 0) this.applyFactory(0);
      const [groupRes, userRes] = await Promise.all([
        api.getAssigneeGroups().catch(() => null),
        api.getAssigneeUsers().catch(() => null),
      ]);
      const groups = (groupRes && groupRes.code === 0) ? groupRes.data : [];
      const users = (userRes && userRes.code === 0) ? userRes.data : [];
      const L = this.data.L || i18n.labels();
      const en = i18n.getLang() === 'en';
      const wrap = (s) => en ? '(' + s + ')' : '（' + s + '）';
      this.setData({
        groups,
        groupNames: [L.noGroup].concat(groups.map(g => g.name)),
        groupIndex: 0,
        users,
        userNames: [L.noSuggested].concat(users.map(u => u.name + (u.group ? wrap(i18n.translateText(u.group)) : ''))),
        userIndex: 0,
      });
    } catch (e) {
      wx.showToast({ title: '基础数据加载失败', icon: 'none' });
    }
  },

  applyFactory(index) {
    const factory = this.allFactories[index];
    let workshops = factory ? (factory.workshops || []) : [];
    if (this.data.type === 'gamba') {
      const allLabel = i18n.translateText('全部车间');
      workshops = [{ id: 0, name: allLabel, lines: [] }].concat(workshops);
    }
    this.setData({
      factoryIndex: index,
      workshops,
      workshopNames: workshops.map((w) => w.name),
      workshopIndex: -1,
      lines: [],
      lineNames: [],
      lineIndex: -1,
      equipment: [],
      equipmentNames: [],
      equipmentIndex: -1,
    });
  },

  applyWorkshop(index) {
    const workshop = this.data.workshops[index];
    const isAllWorkshops = workshop && workshop.id === 0;
    const rawLines = (workshop && !isAllWorkshops) ? (workshop.lines || []) : [];
    const lines = this.data.type === 'gamba' && !isAllWorkshops
      ? [{ id: 0, name: i18n.translateText('全部产线'), equipment: [] }].concat(rawLines)
      : rawLines;
    this.setData({
      workshopIndex: index,
      lines,
      lineNames: lines.map((l) => l.name),
      lineIndex: this.data.type === 'gamba' && !isAllWorkshops && lines.length > 0 ? 0 : -1,
      equipment: [],
      equipmentNames: [],
      equipmentIndex: -1,
    });
  },

  applyLine(index) {
    const line = this.data.lines[index];
    const equipment = (line && line.id) ? (line.equipment || []) : [];
    this.setData({
      lineIndex: index,
      equipment,
      equipmentNames: equipment.map((e) => e.name),
      equipmentIndex: -1,
    });
  },

  onFactoryChange(e) {
    this.applyFactory(Number(e.detail.value));
  },

  onWorkshopChange(e) {
    this.applyWorkshop(Number(e.detail.value));
  },

  onLineChange(e) {
    this.applyLine(Number(e.detail.value));
  },

  onEquipmentChange(e) {
    this.setData({ equipmentIndex: Number(e.detail.value) });
  },

  onFrequencyChange(e) {
    this.setData({ frequencyIndex: Number(e.detail.value) });
  },

  onGroupChange(e) {
    this.setData({ groupIndex: Number(e.detail.value) });
  },

  onUserChange(e) {
    this.setData({ userIndex: Number(e.detail.value) });
  },

  onFieldInput(e) {
    const field = e.currentTarget.dataset.field;
    this.setData({ ['form.' + field]: e.detail.value });
  },

  onDateChange(e) {
    this.setData({ 'form.date': e.detail.value });
  },

  onStartDateChange(e) {
    this.setData({ 'form.start_date': e.detail.value });
  },

  onEndDateChange(e) {
    this.setData({ 'form.end_date': e.detail.value });
  },

  onTimeChange(e) {
    this.setData({ 'form.execution_time': e.detail.value });
  },

  addChecklistRow() {
    const row = newChecklistRow();
    const opts = this.data.resultOptions || RESULT_LABELS;
    row.resultLabel = opts[0];
    const rows = this.data.checklistRows.concat([row]);
    this.setData({ checklistRows: rows });
  },

  removeChecklistRow(e) {
    const index = Number(e.currentTarget.dataset.index);
    let rows = this.data.checklistRows.filter((_, i) => i !== index);
    if (!rows.length) {
      const row = newChecklistRow();
      row.resultLabel = (this.data.resultOptions || RESULT_LABELS)[0];
      rows = [row];
    }
    this.setData({ checklistRows: rows });
  },

  onChecklistInput(e) {
    const { index, field } = e.currentTarget.dataset;
    const key = 'checklistRows[' + index + '].' + field;
    this.setData({ [key]: e.detail.value });
  },

  onChecklistResultChange(e) {
    const index = Number(e.currentTarget.dataset.index);
    const idx = Number(e.detail.value);
    const opts = this.data.resultOptions || RESULT_LABELS;
    this.setData({
      ['checklistRows[' + index + '].result']: RESULT_KEYS[idx],
      ['checklistRows[' + index + '].resultLabel']: opts[idx],
      ['checklistRows[' + index + '].resultIndex']: idx,
    });
  },

  buildChecklistRows() {
    return (this.data.checklistRows || [])
      .map(r => ({ content: (r.content || '').trim(), standard: (r.standard || '').trim(), result: r.result || 'pending' }))
      .filter(r => r.content);
  },

  chooseMedia() {
    const remain = 9 - this.data.mediaFiles.length;
    if (remain <= 0) {
      wx.showToast({ title: '最多上传9个文件', icon: 'none' });
      return;
    }
    wx.chooseMedia({
      count: remain,
      mediaType: ['image', 'video'],
      sourceType: ['album', 'camera'],
      success: (res) => {
        const files = (res.tempFiles || []).map(f => ({
          tempFilePath: f.tempFilePath,
          thumbPath: f.thumbTempFilePath || f.tempFilePath,
          type: f.fileType || (f.duration ? 'video' : 'image'),
          size: f.size,
        }));
        this.setData({ mediaFiles: this.data.mediaFiles.concat(files) });
      },
    });
  },

  removeMedia(e) {
    const index = Number(e.currentTarget.dataset.index);
    this.setData({ mediaFiles: this.data.mediaFiles.filter((_, i) => i !== index) });
  },

  async submit() {
    const { type, form, workshopIndex, lineIndex, equipmentIndex, frequencyIndex } = this.data;
    if (this.data.factoryIndex < 0 || workshopIndex < 0) {
      wx.showToast({ title: '请选择工厂和车间', icon: 'none' });
      return;
    }
    const workshop = this.data.workshops[workshopIndex];
    const allWorkshops = type === 'gamba' && workshop && workshop.id === 0;
    if (!allWorkshops && type !== 'gamba' && lineIndex < 0) {
      wx.showToast({ title: '请选择产线', icon: 'none' });
      return;
    }
    const needEquipment = ['maintenance', 'inspection', 'repair'].includes(type);
    if (needEquipment && equipmentIndex < 0) {
      wx.showToast({ title: '请选择设备', icon: 'none' });
      return;
    }
    if (this.data.submitting) return;

    const line = lineIndex >= 0 ? this.data.lines[lineIndex] : null;
    const payload = {
      type,
      workshop_id: allWorkshops ? undefined : workshop.id,
      all_workshops: allWorkshops || undefined,
      line_id: allWorkshops ? 0 : (line ? line.id : 0),
      checklist_items: this.buildChecklistRows(),
    };
    if (this.data.groupIndex > 0) payload.assigned_group_id = this.data.groups[this.data.groupIndex - 1].id;
    if (this.data.userIndex > 0) payload.suggested_assignee_id = this.data.users[this.data.userIndex - 1].id;
    if (equipmentIndex >= 0) payload.equipment_id = this.data.equipment[equipmentIndex].id;

    if (type === 'production') {
      payload.date = form.date;
      payload.product_name = form.product_name;
      payload.planned_quantity = Number(form.planned_quantity || 0);
    } else if (type === 'repair') {
      payload.fault_description = form.fault_description;
      payload.possible_cause = form.possible_cause;
      payload.contact_name = form.contact_name;
      payload.contact_phone = form.contact_phone;
      payload.estimated_duration = form.estimated_duration;
    } else if (type === 'redcard') {
      payload.problem_description = form.problem_description;
    } else if (type === 'gamba') {
      payload.title = form.title;
      payload.route = form.route;
    } else {
      payload.start_date = form.start_date;
      payload.end_date = form.end_date;
      payload.frequency = this.frequencyValues[frequencyIndex];
      payload.execution_time = form.execution_time;
    }

    this.setData({ submitting: true });
    wx.showLoading({ title: '提交中' });
    try {
      const res = await api.createTask(payload);
      if (res.code === 0) {
        const uploads = this.data.mediaFiles.map(f =>
          api.uploadTaskAttachment(f.tempFilePath, { type, task_id: res.data.id }).catch(() => null)
        );
        if (uploads.length) {
          wx.showLoading({ title: '上传媒体' });
          await Promise.all(uploads);
        }
        wx.hideLoading();
        wx.showToast({ title: '创建成功', icon: 'success' });
        app.globalData.defaultTaskTab = 'pending';
        setTimeout(() => {
          wx.switchTab({ url: '/pages/my-created-tasks/my-created-tasks' });
        }, 700);
      } else {
        wx.hideLoading();
        wx.showToast({ title: res.msg || '创建失败', icon: 'none' });
      }
    } catch (e) {
      wx.hideLoading();
      wx.showToast({ title: '网络错误', icon: 'none' });
    }
    this.setData({ submitting: false });
  },

  onShow() {
    const L = i18n.labels();
    const lang = i18n.getLang();
    const type = this.data.type;
    const meta = TYPE_META[type];
    if (!meta) {
      this.setData({ L });
      i18n.applyNavTitle(this.route);
      return;
    }
    const typeTitle = i18n.translateText(meta.title, lang);
    const opts = FREQUENCY_OPTIONS[type] || [];
    const frequencies = opts.map(x => i18n.translateText(x[1], lang));
    const resultOptions = RESULT_LABELS.map(x => i18n.translateText(x, lang));
    const rows = (this.data.checklistRows || []).map(r => Object.assign({}, r, {
      resultLabel: resultOptions[r.resultIndex] || resultOptions[0],
    }));
    const en = lang === 'en';
    const wrap = (s) => en ? '(' + s + ')' : '（' + s + '）';
    this.setData({
      L,
      typeTitle,
      frequencies,
      resultOptions,
      checklistRows: rows,
      groupNames: [L.noGroup].concat((this.data.groups || []).map(g => g.name)),
      userNames: [L.noSuggested].concat((this.data.users || []).map(u => u.name + (u.group ? wrap(i18n.translateText(u.group)) : ''))),
    });
    wx.setNavigationBarTitle({ title: (L.newTask || '发起新任务') + ' · ' + typeTitle });
  },
});
