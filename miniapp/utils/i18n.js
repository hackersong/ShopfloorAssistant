const DICT = {
  zh: {
    myTasks: '我收的任务', myCreated: '我发的任务', newTask: '发起新任务',
    archive: '档案', me: '我的', all: '全部', production: '生产', maintenance: '保养',
    inspection: '点检', repair: '维修', repairAcceptance: '维修待验收', fives: '5S', redcard: '红牌', gamba: '巡线',
    pending: '待执行', inProgress: '进行中', resolved: '已解决',
    taskAssign: '任务分配', available: '主动接活', searchPlaceholder: '搜索任务...',
    accept: '接单', assign: '组内分活', unassigned: '未分配', suggested: '建议', assignee: '接单人', assignDone: '分活成功', claimDone: '接单成功',
    submitTask: '提交任务', submitting: '正在创建...', checklist: '检查清单', checklistCols: '列：内容 / 标准 / 结果',
    photosVideos: '照片 / 视频', upload: '＋ 上传', addRow: '＋ 新增行',
    assigneeGroup: '接单用户组', suggestedAssignee: '建议接单人', noGroup: '不指定用户组',
    noSuggested: '不指定建议接单人', selectFactory: '请选择工厂', selectWorkshop: '请选择车间',
    selectLine: '请选择产线', selectEquipment: '请选择设备', allWorkshops: '全部车间', allLines: '全部产线',
    dispatchTitle: '选择任务类型', dispatchSub: '根据您的权限，可发起以下任务',
    adminTitle: '⚙ 后台管理', taskSummary: '任务概览', totalTasks: '任务总数', closeRate: '关闭率', effectiveHours: '有效工时',
    language: '语言 / Language', logout: '退出登录', profile: '个人资料', name: '姓名', department: '部门', superior: '上级', phone: '联系电话',
    noData: '暂无数据', noTasks: '暂无任务', loading: '加载中...', save: '保存', cancel: '取消', edit: '编辑', del: '删除', add: '新增',
    back: '返回', completeWalk: '完成巡线', addFinding: '登记问题', saveChecklist: '保存检查记录',
    findingDesc: '输入问题描述', follower: '建议跟进人', expectedDate: '期望完成日期',
    finishRepair: '结束维修并提交验收', solution: '解决方案', consumedParts: '消耗备件',
 acceptPass: '验收通过', rework: '返修', score: '维修评分（0-5）',
    status: '状态', workshop: '车间', line: '产线', owner: '负责人', date: '日期',
    checkItems: '检查项', result: '检查结果', remark: '备注', remarkPlaceholder: '输入备注 / 评论',
    startCheck: '开始检查', completeTask: '完成任务', saveSuccess: '保存成功', completeSuccess: '已完成',
    allTypes: '全部类型', taskDetail: '任务详情', noMore: '没有更多了',
    resultPending: '待检查', resultPass: '合格', resultFail: '不合格', resultNa: '不适用',
    scoreUnit: '分',
  },
  en: {
    myTasks: 'My Tasks', myCreated: 'Created', newTask: 'New Task',
    archive: 'Archive', me: 'Me', all: 'All', production: 'Production', maintenance: 'Maintenance',
    inspection: 'Inspection', repair: 'Repair', repairAcceptance: 'Repair Acceptance', fives: '5S', redcard: 'Red Card', gamba: 'Gemba',
    pending: 'Pending', inProgress: 'In Progress', resolved: 'Resolved',
    taskAssign: 'Assignment', available: 'Available', searchPlaceholder: 'Search tasks...',
    accept: 'Accept', assign: 'Assign', unassigned: 'Unassigned', suggested: 'Suggested', assignee: 'Assignee', assignDone: 'Assigned', claimDone: 'Claimed',
    submitTask: 'Submit Task', submitting: 'Creating...', checklist: 'Checklist', checklistCols: 'Content / Standard / Result',
    photosVideos: 'Photos / Videos', upload: '+ Upload', addRow: '+ Add Row',
    assigneeGroup: 'Assignee Group', suggestedAssignee: 'Suggested Assignee', noGroup: 'No group',
    noSuggested: 'No suggested assignee', selectFactory: 'Select factory', selectWorkshop: 'Select workshop',
    selectLine: 'Select line', selectEquipment: 'Select equipment', allWorkshops: 'All Workshops', allLines: 'All Lines',
    dispatchTitle: 'New Task', dispatchSub: 'You can create the following tasks',
    adminTitle: '⚙ Admin', taskSummary: 'Task Summary', totalTasks: 'Total Tasks', closeRate: 'Close Rate', effectiveHours: 'Effective Hours',
    language: 'Language / 语言', logout: 'Log Out', profile: 'Profile', name: 'Name', department: 'Department', superior: 'Supervisor', phone: 'Phone',
    noData: 'No data', noTasks: 'No tasks', loading: 'Loading...', save: 'Save', cancel: 'Cancel', edit: 'Edit', del: 'Delete', add: 'Add',
    back: 'Back', completeWalk: 'Complete Walk', addFinding: 'Add Finding', saveChecklist: 'Save Checklist',
    findingDesc: 'Describe the issue', follower: 'Recommended Follower', expectedDate: 'Expected Date',
    finishRepair: 'Finish and Submit', solution: 'Solution', consumedParts: 'Consumed Parts',
 acceptPass: 'Accept', rework: 'Rework', score: 'Service Score (0-5)',
    status: 'Status', workshop: 'Workshop', line: 'Production Line', owner: 'Owner', date: 'Date',
    checkItems: 'Check Items', result: 'Result', remark: 'Remark', remarkPlaceholder: 'Remark / comment',
    startCheck: 'Start Check', completeTask: 'Complete Task', saveSuccess: 'Saved', completeSuccess: 'Completed',
    allTypes: 'All Types', taskDetail: 'Task Details', noMore: 'No more data',
    resultPending: 'Pending', resultPass: 'Pass', resultFail: 'Fail', resultNa: 'N/A',
    scoreUnit: 'pts',
  },
};

const TAB_LABELS = {
  zh: ['我收的任务', '我发的任务', '发起新任务', '档案', '我的'],
  en: ['My Tasks', 'Created', 'New Task', 'Archive', 'Me'],
};

function getLang() {
  const app = getApp();
  return (app && app.globalData && app.globalData.lang) || wx.getStorageSync('lang') || 'zh';
}

function applyTabBar(lang) {
  const l = lang || getLang();
  const list = TAB_LABELS[l] || TAB_LABELS.zh;
  list.forEach((text, index) => {
    wx.setTabBarItem({ index, text, fail: () => {} });
  });
}


const PHRASES = require('./i18n-phrases');

const PAGE_TITLES = {
  'pages/login/login': ['登录', 'Sign In'],
  'pages/home/home': ['工作台', 'Dashboard'],
  'pages/my-tasks/my-tasks': ['我收的任务', 'My Tasks'],
  'pages/my-created-tasks/my-created-tasks': ['我发的任务', 'Created Tasks'],
  'pages/dispatch/dispatch': ['发起新任务', 'New Task'],
  'pages/task-create/task-create': ['发起新任务', 'New Task'],
  'pages/handover/handover': ['交接班', 'Shift Handover'],
  'pages/production/list': ['生产任务', 'Production Tasks'],
  'pages/production/detail': ['生产任务详情', 'Production Task Details'],
  'pages/maintenance/list': ['设备保养', 'Maintenance'],
  'pages/maintenance/detail': ['保养任务详情', 'Maintenance Task Details'],
  'pages/inspection/list': ['设备点检', 'Inspection'],
  'pages/inspection/detail': ['点检任务详情', 'Inspection Task Details'],
  'pages/repair/list': ['设备维修', 'Repair'],
  'pages/repair/detail': ['维修工单详情', 'Repair Order Details'],
  'pages/fives/list': ['5S任务', '5S Tasks'],
  'pages/fives/detail': ['5S 任务详情', '5S Task Details'],
  'pages/redcard/list': ['红牌任务', 'Red Card Tasks'],
  'pages/redcard/detail': ['红牌任务详情', 'Red Card Task Details'],
  'pages/gamba/list': ['巡线任务', 'Gemba Walk Tasks'],
  'pages/gamba/detail': ['巡线任务详情', 'Gemba Walk Task Details'],
  'pages/notifications/notifications': ['通知中心', 'Notifications'],
  'pages/data-review/data-review': ['档案', 'Archive'],
  'pages/admin/admin': ['我的', 'Me'],
};

const ZH_PHRASE_LABELS = {};
Object.keys(PHRASES).forEach(k => { ZH_PHRASE_LABELS[k] = k; });

function labels(lang) {
  const l = lang || getLang();
  if (l === 'en') {
    return Object.assign({}, DICT.en, PHRASES);
  }
  return Object.assign({}, DICT.zh, ZH_PHRASE_LABELS);
}

function translateText(text, lang) {
  if (!text || !/[\u4e00-\u9fff]/.test(text)) return text;
  if ((lang || getLang()) !== 'en') return text;
  if (PHRASES[text]) return PHRASES[text];
  const trimmed = text.trim();
  if (PHRASES[trimmed]) return text.replace(trimmed, PHRASES[trimmed]);
  const m = trimmed.match(/^([^\u4e00-\u9fff]*)([\u4e00-\u9fff].*?)([^\u4e00-\u9fff]*)$/);
  if (m && PHRASES[m[2]]) return text.replace(trimmed, m[1] + PHRASES[m[2]] + m[3]);
  return text;
}

function translateDeep(value, lang) {
  if ((lang || getLang()) !== 'en') return value;
  if (typeof value === 'string') return translateText(value, 'en');
  if (Array.isArray(value)) return value.map(v => translateDeep(v, 'en'));
  if (value && typeof value === 'object') {
    const out = {};
    Object.keys(value).forEach(k => { out[k] = translateDeep(value[k], 'en'); });
    return out;
  }
  return value;
}

function applyNavTitle(route) {
  let r = route;
  if (!r && typeof getCurrentPages === 'function') {
    const pages = getCurrentPages();
    if (pages && pages.length) r = pages[pages.length - 1].route || '';
  }
  const item = PAGE_TITLES[r];
  if (!item) return;
  const l = getLang();
  wx.setNavigationBarTitle({ title: l === 'en' ? item[1] : item[0], fail: () => {} });
}

module.exports = { DICT, labels, getLang, applyTabBar, translateText, translateDeep, applyNavTitle };
