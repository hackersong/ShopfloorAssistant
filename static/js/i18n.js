(function () {
  var MAP = Object.assign({}, window.I18N_MAP || {}, {
    '车间助手': 'Shopfloor Assistant',
    '我收的任务': 'My Received Tasks',
    '我发的任务': 'My Created Tasks',
    '发起新任务': 'New Task',
    '任务分配': 'Task Assignment',
    '主动接活': 'Available Tasks',
    '档案': 'Archive',
    '我的': 'Profile',
    '我的任务': 'My Tasks',
    '待执行': 'Pending',
    '进行中': 'In Progress',
    '已解决': 'Resolved',
    '已发起的任务': 'My Created Tasks',
    '首页': 'Home',
    '全部': 'All',
    '全部类型': 'All Types',
    '全部状态': 'All Status',
    '生产': 'Production',
    '保养': 'Maintenance',
    '点检': 'Inspection',
    '维修': 'Repair',
    '红牌': 'Red Card',
    '巡线': 'Gemba',
    '生产任务': 'Production Task',
    '设备保养': 'Equipment Maintenance',
    '设备点检': 'Equipment Inspection',
    '设备维修': 'Equipment Repair',
    '红牌任务': 'Red Card Task',
    '巡线管理': 'Gemba Walk',
    '5S管理': '5S Management',
    '数据复盘': 'Data Review',
    '后台管理': 'Admin',
    '用户组': 'User Groups',
    '用户': 'Users',
    '工厂': 'Factory',
    '车间': 'Workshop',
    '全部车间': 'All Workshops',
    '产线': 'Line',
    '全部产线': 'All Lines',
    '设备': 'Equipment',
    '日期': 'Date',
    '时间': 'Time',
    '任务类型': 'Task Type',
    '任务标题': 'Task Title',
    '状态': 'Status',
    '操作': 'Actions',
    '查看': 'View',
    '编辑': 'Edit',
    '删除': 'Delete',
    '新增': 'Add',
    '保存': 'Save',
    '取消': 'Cancel',
    '关闭': 'Close',
    '返回': 'Back',
    '提交': 'Submit',
    '提交任务': 'Submit Task',
    '创建成功': 'Created successfully',
    '接单': 'Accept',
    '组内分活': 'Assign',
    '接单人': 'Assignee',
    '建议接单人': 'Suggested Assignee',
    '接单用户组': 'Assignee Group',
    '不指定用户组': 'No group',
    '不指定建议接单人': 'No suggested assignee',
    '未分配': 'Unassigned',
    '未指派': 'Unassigned',
    '建议': 'Suggested',
    '待办': 'To Do',
    '待验收': 'Pending Acceptance',
    '已完成': 'Completed',
    '待处理': 'Pending',
    '已接单': 'Accepted',
    '维修中': 'Repairing',
    '已关闭': 'Closed',
    '挂起': 'Suspended',
    '已挂起': 'Suspended',
    '验收通过': 'Accept',
    '返修': 'Rework',
    '结束维修': 'Finish Repair',
    '提交验收': 'Submit for Acceptance',
    '结束维修并提交验收': 'Finish and Submit',
    '解决方案': 'Solution',
    '消耗备件': 'Consumed Parts',
    '维修评分（0-5）': 'Service Score (0-5)',
    '服务评分': 'Service Score',
    '故障描述': 'Fault Description',
    '可能原因': 'Possible Cause',
    '报修信息': 'Repair Request',
    '维修进度': 'Repair Progress',
    '维修记录': 'Repair Records',
    '维修历史': 'Repair History',
    '验收结果': 'Acceptance Result',
    '待检查': 'Pending',
    '合格': 'Pass',
    '不合格': 'Fail',
    '不适用': 'N/A',
    '符合': 'Pass',
    '不符合': 'Fail',
    '检查清单': 'Checklist',
    '检查内容': 'Content',
    '内容': 'Content',
    '标准': 'Standard',
    '结果': 'Result',
    '备注': 'Remark',
    '新增行': 'Add Row',
    '照片 / 视频': 'Photos / Videos',
    '上传': 'Upload',
    '保存检查记录': 'Save Checklist',
    '发现问题': 'Findings',
    '登记问题': 'Register Finding',
    '问题描述': 'Description',
    '问题等级': 'Severity',
    '等级': 'Severity',
    '建议跟进人': 'Recommended Follower',
    '期望完成日期': 'Expected Date',
    '完成巡线': 'Complete Walk',
    '巡线主题': 'Gemba Topic',
    '巡线路线': 'Route',
    '巡线日期': 'Walk Date',
    '基本信息': 'Basic Info',
    '负责人': 'Owner',
    '创建人': 'Created By',
    '一般': 'Low',
    '重要': 'Medium',
    '紧急': 'High',
    '每日': 'Daily',
    '每周': 'Weekly',
    '每两周': 'Bi-weekly',
    '每月': 'Monthly',
    '每季度': 'Quarterly',
    '每半年': 'Semi-annually',
    '每年': 'Yearly',
    '频率': 'Frequency',
    '开始日期': 'Start Date',
    '结束日期': 'End Date',
    '执行时间': 'Execution Time',
    '生产日期': 'Production Date',
    '产品名称': 'Product Name',
    '计划产量': 'Planned Qty',
    '指派班长': 'Assigned Leader',
    '指派产线班长': 'Assigned Line Leader',
    '故障现象': 'Fault Symptom',
    '联系人': 'Contact',
    '联系电话': 'Phone',
    '预计时长': 'Estimated Duration',
    '预计完成日期': 'Expected Date',
    '任务概览': 'Task Summary',
    '任务总数': 'Total Tasks',
    '关闭率': 'Close Rate',
    '有效工时': 'Effective Hours',
    '语言': 'Language',
    '个人资料': 'Profile',
    '退出登录': 'Log Out',
    '姓名': 'Name',
    '部门': 'Department',
    '上级': 'Supervisor',
    '通知': 'Notifications',
    '确认删除': 'Confirm Delete',
    '删除任务': 'Delete Task',
    '保存成功': 'Saved successfully',
    '操作失败': 'Operation failed',
    '加载中...': 'Loading...',
    '暂无数据': 'No data',
    '暂无任务': 'No tasks',
    '确定要删除该记录吗？': 'Delete this record?',
    '确定退出当前账号？': 'Log out now?',
    '语言 / Language': 'Language / 语言',
    '中文': 'Chinese',
  });

  function translateText(s) {
    if (!s || !/[\u4e00-\u9fff]/.test(s)) return s;
    var trimmed = s.trim();
    if (MAP[trimmed]) {
      return s.replace(trimmed, MAP[trimmed]);
    }
    var prefixMatch = trimmed.match(/^([^\u4e00-\u9fff]*)([\u4e00-\u9fff].*?)([^\u4e00-\u9fff]*)$/);
    if (prefixMatch && MAP[prefixMatch[2]]) {
      return s.replace(trimmed, prefixMatch[1] + MAP[prefixMatch[2]] + prefixMatch[3]);
    }
    var out = s;
    Object.keys(MAP).sort(function (a, b) { return b.length - a.length; }).forEach(function (k) {
      if (out.indexOf(k) >= 0) out = out.split(k).join(MAP[k]);
    });
    return out;
  }

  var observer = null;
  function startObserver() {
    if (observer || !window.MutationObserver) return;
    observer = new MutationObserver(function (mutations) {
      mutations.forEach(function (m) {
        m.addedNodes.forEach(function (n) {
          if (n.nodeType === 1) translateNode(n);
          else if (n.nodeType === 3) translateTextNode(n);
        });
      });
    });
    observer.observe(document.body, { childList: true, subtree: true });
  }

  function translateTextNode(node) {
    if (!node.nodeValue || !/[\u4e00-\u9fff]/.test(node.nodeValue)) return;
    if (node.parentNode && /^(SCRIPT|STYLE|TEXTAREA)$/.test(node.parentNode.tagName)) return;
    if (node._i18nOrig === undefined) node._i18nOrig = node.nodeValue;
    node.nodeValue = translateText(node._i18nOrig);
  }

  function translateNode(root) {
    if (!root || root.nodeType !== 1) return;
    if (/^(SCRIPT|STYLE)$/.test(root.tagName)) return;
    var walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null, false);
    var nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach(translateTextNode);
    if (root.querySelectorAll) {
      root.querySelectorAll('[placeholder],[title]').forEach(function (el) {
        ['placeholder', 'title'].forEach(function (attr) {
          var origKey = '_i18n_' + attr;
          if (el.getAttribute(attr) && el[origKey] === undefined) el[origKey] = el.getAttribute(attr);
          if (el[origKey]) el.setAttribute(attr, translateText(el[origKey]));
        });
      });
      root.querySelectorAll('option').forEach(function (el) {
        if (el.textContent && /[\u4e00-\u9fff]/.test(el.textContent)) {
          if (el._i18nOrig === undefined) el._i18nOrig = el.textContent;
          el.textContent = translateText(el._i18nOrig);
        }
      });
    }
  }

  window.applyI18n = function (root) {
    if (window.APP_LANG !== 'en') return;
    translateNode(root || document.body);
    startObserver();
  };

  if (window.APP_LANG === 'en') {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', function () { window.applyI18n(document.body); });
    } else {
      window.applyI18n(document.body);
    }
  }
})();
