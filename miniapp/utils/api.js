// 车间助手 API 工具模块
const i18n = require('./i18n');
const getAppInstance = () => getApp();

const BASE = () => getAppInstance().globalData.baseUrl;

const LABEL_KEYS = {
  msg: 1, label: 1, status_label: 1, type_name: 1, severity_label: 1,
  role_name: 1, message: 1, error: 1, frequency: 1, frequency_label: 1,
};

function translateLabels(value) {
  if (Array.isArray(value)) return value.map(translateLabels);
  if (!value || typeof value !== 'object') return value;
  const out = {};
  Object.keys(value).forEach((k) => {
    const v = value[k];
    if (typeof v === 'string' && LABEL_KEYS[k]) {
      out[k] = i18n.translateText(v, 'en');
    } else if (v && typeof v === 'object') {
      out[k] = translateLabels(v);
    } else {
      out[k] = v;
    }
  });
  return out;
}

function request(method, path, data = null) {
  return new Promise((resolve, reject) => {
    const url = BASE() + path;
    const token = wx.getStorageSync('token') || getAppInstance().globalData.token;
    const header = { 'Content-Type': 'application/json' };
    if (token) {
      header['Authorization'] = 'Bearer ' + token;
    }
    wx.request({
      url, method, data, header,
      success(res) {
        if (res.statusCode === 401) {
          getAppInstance().clearLogin();
          reject(new Error('登录已过期'));
          return;
        }
        if (res.statusCode >= 200 && res.statusCode < 300) {
          let payload = res.data;
          try {
            if (i18n.getLang() === 'en' && payload && typeof payload === 'object') {
              payload = translateLabels(payload);
            }
          } catch (e) {}
          resolve(payload);
        } else {
          reject(new Error(i18n.translateText(res.data?.msg || '请求失败')));
        }
      },
      fail(err) {
        wx.showToast({ title: i18n.translateText('网络错误'), icon: 'none' });
        reject(err);
      }
    });
  });
}

module.exports = {
  get: (path, data) => request('GET', path, data),
  post: (path, data) => request('POST', path, data),

  // ---- 认证 ----
  login: (username, password) => request('POST', '/api/login/', { username, password }),
  getUserInfo: () => request('GET', '/api/user-info/'),

  // ---- 级联查询 ----
  getFactories: () => request('GET', '/api/factories/'),
  getWorkshopsByFactory: (fid) => request('GET', `/api/workshops-by-factory/${fid}/`),
  getLinesByWorkshop: (wid) => request('GET', `/api/lines-by-workshop/${wid}/`),
  getEquipmentByLine: (lid) => request('GET', `/api/equipment-by-line/${lid}/`),
  getEquipmentSelectData: () => request('GET', '/api/equipment-select-data/'),
  getLineLeader: (lid) => request('GET', `/api/line-leader/${lid}/`),
  getAssignedUsers: (lid) => request('GET', `/api/assigned-users/${lid}/`),
  getTemplatesForEquipment: (eid) => request('GET', `/api/templates-for-equipment/${eid}/`),

  // ---- 我的任务 ----
  getMyTasks: (status) => request('GET', `/api/my-tasks/?status=${status || ''}`),
  getCreatedTasks: (status) => request('GET', `/api/my-tasks/?scope=created&status=${status || ''}`),

  // ---- 生产任务 ----
  getProductionList: (page = 1) => request('GET', `/api/production/list/?page=${page}`),
  getProductionDetail: (id) => request('GET', `/api/production/${id}/`),
  productionUpdateStatus: (id, data) => request('POST', `/api/production/${id}/update-status/`, data),

  // ---- 保养任务 ----
  getMaintenanceList: (page = 1) => request('GET', `/api/maintenance/list/?page=${page}`),
  getMaintenanceDetail: (id) => request('GET', `/api/maintenance/${id}/`),
  maintenanceExecute: (id, data) => request('POST', `/api/maintenance/${id}/execute/`, data),

  // ---- 点检任务 ----
  getInspectionList: (page = 1) => request('GET', `/api/inspection/list/?page=${page}`),
  getInspectionDetail: (id) => request('GET', `/api/inspection/${id}/`),
  inspectionExecute: (id, data) => request('POST', `/api/inspection/${id}/execute/`, data),

  // ---- 维修任务 ----
  getRepairList: (page = 1) => request('GET', `/api/repair/list/?page=${page}`),
  getRepairDetail: (id) => request('GET', `/api/repair/${id}/`),
  repairAction: (id, data) => request('POST', `/api/repair/${id}/action/`, data),

  // ---- 5S 任务 ----
  getFivesList: (page = 1) => request('GET', `/api/fives/list/?page=${page}`),
  getFivesDetail: (id) => request('GET', `/api/fives/${id}/`),
  fivesUpdateStatus: (id, data) => request('POST', `/api/fives/${id}/update-status/`, data),

  // ---- 红牌任务 ----
  getRedcardList: (page = 1) => request('GET', `/api/redcard/list/?page=${page}`),
  getRedcardDetail: (id) => request('GET', `/api/redcard/${id}/`),
  redcardUpdateStatus: (id, data) => request('POST', `/api/redcard/${id}/update-status/`, data),

  // ---- 数据复盘 ----
  getStats: (weekStart) => request('GET', `/api/data-review/stats/?week_start=${weekStart || 'all'}`),
  getFaultBreakdown: (type, id, weekStart) => request('GET', `/api/data-review/fault-breakdown/?type=${type}&id=${id || ''}&week_start=${weekStart || 'all'}`),

  // ---- 后台管理 ----
  getAdminFactories: () => request('GET', '/api/admin/factories/'),
  saveFactory: (data) => request('POST', '/api/admin/save-factory/', data),
  deleteFactory: (id) => request('POST', `/api/admin/delete-factory/${id}/`),
  getAdminWorkshops: (fid) => request('GET', `/api/admin/workshops/${fid ? '?factory_id=' + fid : ''}`),
  saveWorkshop: (data) => request('POST', '/api/admin/save-workshop/', data),
  deleteWorkshop: (id) => request('POST', `/api/admin/delete-workshop/${id}/`),
  getAdminLines: (wid) => request('GET', `/api/admin/lines/${wid ? '?workshop_id=' + wid : ''}`),
  saveLine: (data) => request('POST', '/api/admin/save-line/', data),
  deleteLine: (id) => request('POST', `/api/admin/delete-line/${id}/`),
  getAdminEquipment: (lid) => request('GET', `/api/admin/equipment/${lid ? '?line_id=' + lid : ''}`),
  saveEquipment: (data) => request('POST', '/api/admin/save-equipment/', data),
  deleteEquipment: (id) => request('POST', `/api/admin/delete-equipment/${id}/`),
  getAdminUsers: () => request('GET', '/api/admin/users/'),
  saveUser: (data) => request('POST', '/api/admin/save-user/', data),
  deleteUser: (id) => request('POST', `/api/admin/delete-user/${id}/`),
  getAdminRoles: () => request('GET', '/api/admin/roles/'),
  getAdminDepartments: () => request('GET', '/api/admin/departments/'),
  getAdminGroups: () => request('GET', '/api/admin/groups/'),
  saveGroup: (data) => request('POST', '/api/admin/save-group/', data),
  deleteGroup: (id) => request('POST', `/api/admin/delete-group/${id}/`),
  setLanguage: (language) => request('POST', '/api/set-language/', { language }),
  getTeamInfo: () => request('GET', '/api/team/info/'),
  getTeamTasks: (scope = 'assign') => request('GET', `/api/team/tasks/?scope=${scope}`),
  teamAssign: (data) => request('POST', '/api/team/assign/', data),
  teamClaim: (data) => request('POST', '/api/team/claim/', data),

  // ---- 任务创建 / 派单 ----
  createTask: (data) => request('POST', '/api/tasks/create/', data),
  deleteTask: (type, id) => request('POST', '/api/tasks/delete/', { type, id }),
  uploadTaskAttachment: (filePath, data) => new Promise((resolve, reject) => {
    const token = wx.getStorageSync('token') || getAppInstance().globalData.token;
    wx.uploadFile({
      url: BASE() + '/api/tasks/attachments/',
      filePath,
      name: 'file',
      formData: data,
      header: token ? { Authorization: 'Bearer ' + token } : {},
      success(res) {
        try {
          const body = JSON.parse(res.data || '{}');
          if (res.statusCode >= 200 && res.statusCode < 300) resolve(body);
          else reject(new Error(body.msg || '上传失败'));
        } catch (e) {
          reject(new Error('上传结果解析失败'));
        }
      },
      fail: reject,
    });
  }),
  getAssigneeGroups: () => request('GET', '/api/assignee-groups/'),
  getAssigneeUsers: () => request('GET', '/api/assignee-users/'),

  // ---- 巡线任务 ----
  getGambaList: (page = 1) => request('GET', `/api/gamba/list/?page=${page}`),
  getGambaDetail: (id) => request('GET', `/api/gamba/${id}/`),
  createGamba: (data) => request('POST', '/api/gamba/create/', data),
  gambaAction: (id, data) => request('POST', `/api/gamba/${id}/action/`, data),

  // ---- 通知中心 ----
  getNotifications: () => request('GET', '/api/notifications/'),
  readNotification: (data) => request('POST', '/api/notifications/read/', data),
};
