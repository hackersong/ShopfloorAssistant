const api = require('./api');

function currentType() {
  const pages = getCurrentPages();
  const route = (pages[pages.length - 1] && pages[pages.length - 1].route) || '';
  const parts = route.split('/');
  return parts.length >= 2 ? parts[1] : '';
}

function currentId(page) {
  return page.data.id || page.taskId || (page.data.task && page.data.task.id);
}

module.exports = {
  returnToMyTasks(delay = 600) {
    try {
      const app = getApp();
      if (app && app.globalData) app.globalData.defaultTaskTab = 'pending';
    } catch (e) {}
    setTimeout(() => {
      wx.switchTab({ url: '/pages/my-tasks/my-tasks' });
    }, delay);
  },

  deleteTask() {
    const type = currentType();
    const id = currentId(this);
    if (!type || !id) return;
    wx.showModal({
      title: '删除任务',
      content: '确认删除该任务？删除后不可恢复。',
      success: async (res) => {
        if (!res.confirm) return;
        try {
          const r = await api.deleteTask(type, Number(id));
          if (r.code === 0) {
            wx.showToast({ title: '已删除', icon: 'success' });
            setTimeout(() => wx.navigateBack(), 600);
          } else {
            wx.showToast({ title: r.msg || '删除失败', icon: 'none' });
          }
        } catch (e) {
          wx.showToast({ title: '删除失败', icon: 'none' });
        }
      },
    });
  },

  chooseMedia() {
    const type = currentType();
    const id = currentId(this);
    if (!type || !id) return;
    wx.chooseMedia({
      count: 9,
      mediaType: ['image', 'video'],
      sourceType: ['album', 'camera'],
      success: async (res) => {
        const files = res.tempFiles || [];
        if (!files.length) return;
        wx.showLoading({ title: '上传中' });
        let ok = 0;
        for (const f of files) {
          try {
            const r = await api.uploadTaskAttachment(f.tempFilePath, { type, task_id: id });
            if (r.code === 0) ok += 1;
          } catch (e) {}
        }
        wx.hideLoading();
        wx.showToast({ title: `已上传${ok}个`, icon: 'none' });
        if (ok) {
          if (this.loadDetail) this.loadDetail();
          else if (this.load) this.load();
        }
      },
    });
  },

  previewAttachment(e) {
    const { url, image } = e.currentTarget.dataset;
    if (!url) return;
    if (image === true || image === 'true') {
      wx.previewImage({ urls: [url] });
    } else {
      wx.showToast({ title: '视频/文件请复制地址查看', icon: 'none' });
    }
  },
};
