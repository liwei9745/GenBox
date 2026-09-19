/* Independent WB-1 asset/project shell. No provider or timeline operations. */
(function () {
  'use strict';
  var API = '/api/video-workbench';
  var STORAGE = 'genbox.workbench.v1.';
  var MAX_PREVIEW = 64 * 1024 * 1024;
  var TERMINAL = new Set(['succeeded', 'failed', 'cancelled', 'interrupted']);
  var LABELS = { image: '图片', video: '视频', audio: '音频', preparing: '准备中', queued: '排队中',
    running: '处理中', succeeded: '已完成', failed: '失败', cancelled: '已取消', interrupted: '已中断',
    admission: '检查请求', staging: '暂存', probe: '校验媒体', publish: '保存素材', proxy: '准备预览',
    worker: '本地处理', cleanup: '清理暂存', import: '导入', library: '图库导入' };
  var ERRORS = { auth_required: '请登录后重试。工作台需要管理员身份。',
    not_found: '素材或工程不存在，原有工程引用仍会保留。', job_not_found: '任务记录不存在。',
    conflict: '服务器状态已变化。请检查后重试，不会自动覆盖或重新提交。',
    dependency_missing: '本地媒体工具不可用，请检查 FFmpeg 和 ffprobe。',
    media_corrupt: '素材未通过媒体校验。', unsupported_media: '暂不支持此素材格式。',
    asset_too_large: '素材超过大小限制。', dimension_limit: '素材尺寸超过限制。',
    duration_limit: '素材时长超过限制。', disk_space: '媒体暂存空间不足。',
    forbidden: '当前身份无权访问。', network: '连接未完成；结果可能已保存，请先检查服务器状态。',
    preview_limit: '素材超过浏览器预览上限。', probe_timeout: '媒体校验超时。',
    unsupported_capability: '此操作尚不受支持。', internal: '本地处理未完成，请检查任务状态。' };
  var root, timer, dialog, dialogCleanup, dialogFocus, previewAbort, previewURL;
  var active = false, mounted = false, generation = 0, selection = 0, listing = 0, connecting = false;
  var project = null, refs = [], dirty = false, saving = false, conflict = false, importing = false;
  var assets = [], nextCursor = null, selected = null, unavailable = new Map(), jobs = new Map();
  var rememberedJobs = readIDs('jobs', /^job_[0-9a-f]{64}$/);
  var latestProject = readIDs('project', /^prj_[0-9a-f]{32}$/)[0] || '';

  function byId(id) { return root.querySelector('#' + id); }
  function element(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function button(text, action, className) {
    var node = element('button', 'wb-button ' + (className || ''), text);
    node.type = 'button';
    node.addEventListener('click', action);
    return node;
  }
  function readIDs(key, pattern) {
    try {
      var value = JSON.parse(localStorage.getItem(STORAGE + key) || '[]');
      return Array.isArray(value) ? value.filter(function (id) { return typeof id === 'string' && pattern.test(id); }).slice(-12) : [];
    } catch (_) { return []; }
  }
  function remember(key, ids) {
    var pattern = key === 'project' ? /^prj_[0-9a-f]{32}$/ : key === 'jobs' ? /^job_[0-9a-f]{64}$/ : null;
    if (!pattern || !Array.isArray(ids)) return;
    var safeIDs = ids.filter(function (id) { return typeof id === 'string' && pattern.test(id); }).slice(-12);
    try { localStorage.setItem(STORAGE + key, JSON.stringify(safeIDs)); } catch (_) { /* Storage may be unavailable. */ }
  }
  function requestID() { return 'req_' + crypto.randomUUID().replace(/-/g, ''); }
  function message(error) { return ERRORS[error.code] || '操作未完成，请检查后重试。'; }
  function failure(code, status) { var error = new Error(code); error.code = code; error.status = status; return error; }
  function size(bytes) { return bytes < 1048576 ? Math.ceil(bytes / 1024) + ' KB' : (bytes / 1048576).toFixed(1) + ' MB'; }
  function announce(text, isError) {
    var box = byId('wbNotice');
    box.textContent = text;
    box.classList.toggle('is-error', !!isError);
    box.hidden = !text;
  }
  function report(error) {
    if (error.name === 'AbortError') return;
    announce(message(error), true);
    if (error.code === 'auth_required') byId('wbAuth').hidden = false;
  }
  async function request(path, options) {
    options = Object.assign({}, options || {});
    var headers = new Headers(options.headers || {});
    if (window._adminKey) headers.set('X-Admin-Key', window._adminKey);
    if (options.json !== undefined) {
      headers.set('Content-Type', 'application/json');
      options.body = JSON.stringify(options.json);
      delete options.json;
    }
    options.headers = headers;
    options.cache = 'no-store';
    options.credentials = 'same-origin';
    var response;
    try { response = await fetch(API + path, options); }
    catch (error) { if (error.name === 'AbortError') throw error; throw failure('network'); }
    if (!response.ok) {
      var data;
      try { data = await response.json(); } catch (_) { data = {}; }
      var result = failure(data.error && data.error.code || 'internal', response.status);
      result.stage = data.error && data.error.stage;
      throw result;
    }
    return response;
  }
  async function json(path, options) {
    options = Object.assign({}, options || {});
    if (options.method && options.method !== 'GET') return (await request(path, options)).json();
    var externalSignal = options.signal, controller = new AbortController();
    var timedOut = false;
    function abort() { controller.abort(); }
    if (externalSignal) {
      if (externalSignal.aborted) controller.abort();
      else externalSignal.addEventListener('abort', abort, { once: true });
    }
    options.signal = controller.signal;
    var timeout = setTimeout(function () { timedOut = true; controller.abort(); }, 20000);
    try { return await (await request(path, options)).json(); }
    catch (error) { if (timedOut) throw failure('network'); throw error; }
    finally {
      clearTimeout(timeout);
      if (externalSignal) externalSignal.removeEventListener('abort', abort);
    }
  }
  async function boundedBlob(response, limit) {
    var advertised = Number(response.headers.get('Content-Length') || 0);
    if (advertised > limit) {
      if (response.body) await response.body.cancel();
      throw failure('preview_limit');
    }
    var reader = response.body.getReader(), chunks = [], length = 0;
    try {
      while (true) {
        var chunk = await reader.read();
        if (chunk.done) break;
        length += chunk.value.byteLength;
        if (length > limit) { await reader.cancel(); throw failure('preview_limit'); }
        chunks.push(chunk.value);
      }
    } finally { reader.releaseLock(); }
    return new Blob(chunks, { type: response.headers.get('Content-Type') || 'application/octet-stream' });
  }
  function profile(value) {
    var portrait = value === 'portrait_1080p_30';
    return { profile_id: portrait ? 'portrait_1080p_30' : 'landscape_1080p_30',
      canvas: { width: portrait ? 1080 : 1920, height: portrait ? 1920 : 1080 },
      fps: { num: 30, den: 1 }, fit_mode: 'contain' };
  }
  function mount() {
    root = document.getElementById('pageWorkbench');
    if (!root || mounted) return;
    root.innerHTML = `
      <div class="wb-shell">
        <header class="wb-toolbar">
          <div class="wb-brand"><span class="wb-brand-mark" aria-hidden="true">G</span><h1>AI 视频导演工作台</h1></div>
          <div class="wb-project-name"><label class="wb-sr-only" for="wbProjectTitle">工程名称</label><input id="wbProjectTitle" maxlength="200" value="未命名工程"><span id="wbSaveState" role="status">尚未保存</span></div>
          <div class="wb-toolbar-actions">
            <button type="button" id="wbNew" class="wb-button">新建</button>
            <button type="button" id="wbOpen" class="wb-button">打开</button>
            <button type="button" id="wbSaveAs" class="wb-button">另存为</button>
            <button type="button" id="wbSave" class="wb-button wb-primary">保存</button>
          </div>
        </header>
        <div id="wbAuth" class="wb-auth" hidden><span>工作台需要管理员登录。</span><button type="button" id="wbLogin" class="wb-button">登录</button><button type="button" id="wbRetry" class="wb-button">重新连接</button></div>
        <div id="wbNotice" class="wb-notice" role="status" aria-live="polite" hidden></div>
        <div id="wbConflict" class="wb-conflict" hidden><span>未保存草稿已保留。可另存为，或放弃草稿并重新载入。</span><button type="button" id="wbReload" class="wb-button">重新载入</button><button type="button" id="wbConflictSaveAs" class="wb-button">另存为</button></div>
        <div class="wb-panel-switch" role="group" aria-label="工作区面板">
          <button type="button" class="wb-button" data-panel="preview" aria-pressed="true">预览</button>
          <button type="button" class="wb-button" data-panel="assets" aria-pressed="false">素材</button>
          <button type="button" class="wb-button" data-panel="details" aria-pressed="false">属性</button>
        </div>
        <div class="wb-workspace" data-panel="preview">
          <aside class="wb-assets wb-pane" aria-label="素材浏览器">
            <div class="wb-section-heading"><h2>素材</h2><button type="button" id="wbRefreshAssets" class="wb-icon-button" title="刷新素材" aria-label="刷新素材">↻</button></div>
            <div class="wb-import-actions"><button type="button" id="wbImport" class="wb-button wb-primary">＋ 导入素材</button><button type="button" id="wbLibrary" class="wb-button">GenBox 图库</button></div>
            <input id="wbFileInput" class="wb-sr-only" type="file" multiple accept=".png,.jpg,.jpeg,.webp,.mp4,.webm,.wav,.mp3" aria-label="选择导入素材">
            <div class="wb-filters"><label class="wb-sr-only" for="wbAssetKind">素材类型</label><select id="wbAssetKind"><option value="">全部类型</option><option value="image">图片</option><option value="video">视频</option><option value="audio">音频</option></select><label class="wb-sr-only" for="wbAssetQuery">搜索素材 ID</label><input id="wbAssetQuery" type="search" maxlength="128" placeholder="搜索素材 ID"></div>
            <div id="wbAssetList" class="wb-asset-list" aria-label="素材列表"></div>
            <button type="button" id="wbMoreAssets" class="wb-button wb-more" hidden>加载更多</button>
          </aside>
          <section class="wb-preview-pane wb-pane" aria-label="素材预览">
            <div class="wb-section-heading"><h2>预览</h2><span id="wbPreviewKind" class="wb-muted">未选择素材</span></div>
            <div id="wbPreview" class="wb-preview"><div class="wb-empty"><span class="wb-empty-symbol" aria-hidden="true">▻</span><p>尚未选择素材</p></div></div>
            <div id="wbPreviewActions" class="wb-preview-actions"></div>
          </section>
          <aside class="wb-inspector wb-pane" aria-label="工程与素材属性">
            <div class="wb-section-heading"><h2>属性</h2></div>
            <label class="wb-field-label" for="wbProfile">画布</label><select id="wbProfile"><option value="landscape_1080p_30">横屏 · 1920 × 1080</option><option value="portrait_1080p_30">竖屏 · 1080 × 1920</option></select>
            <div class="wb-profile-info">30 fps <span>·</span> 等比适配</div>
            <div id="wbSelectedDetails" class="wb-details"><p class="wb-muted">未选择素材</p></div>
            <button type="button" id="wbAddAsset" class="wb-button wb-primary wb-add" disabled>加入工程</button>
            <dl class="wb-project-details"><dt>工程 ID</dt><dd id="wbProjectID">未保存</dd><dt>版本</dt><dd id="wbRevision">—</dd></dl>
          </aside>
        </div>
        <section class="wb-project-assets" aria-label="工程素材">
          <div class="wb-section-heading"><h2>工程素材 <span id="wbRefCount">0</span></h2><span class="wb-muted" id="wbProjectSummary">尚未添加素材</span></div>
          <div id="wbReferences" class="wb-reference-list"></div>
        </section>
        <section class="wb-jobs" aria-label="本地任务">
          <div class="wb-section-heading"><h2>本地任务 <span id="wbJobCount">0</span></h2><button type="button" id="wbClearJobs" class="wb-button">清除已结束记录</button></div>
          <div id="wbJobList" class="wb-job-list" aria-live="polite"><p class="wb-muted">暂无任务</p></div>
        </section>
      </div>`;
    byId('wbProjectTitle').addEventListener('input', changed);
    byId('wbProfile').addEventListener('change', changed);
    byId('wbNew').addEventListener('click', newProject);
    byId('wbOpen').addEventListener('click', openProjectDialog);
    byId('wbSave').addEventListener('click', function () { saveProject(false); });
    byId('wbSaveAs').addEventListener('click', function () { saveProject(true); });
    byId('wbConflictSaveAs').addEventListener('click', function () { saveProject(true); });
    byId('wbReload').addEventListener('click', function () {
      if (project && window.confirm('放弃未保存草稿，重新载入服务器版本？')) loadProject(project.project_id);
    });
    byId('wbImport').addEventListener('click', function () { byId('wbFileInput').click(); });
    byId('wbFileInput').addEventListener('change', function () {
      var files = Array.from(this.files); this.value = ''; importFiles(files);
    });
    byId('wbLibrary').addEventListener('click', openLibrary);
    byId('wbLogin').addEventListener('click', openAuthDialog);
    byId('wbRetry').addEventListener('click', connect);
    byId('wbRefreshAssets').addEventListener('click', function () { loadAssets(false); });
    byId('wbAssetKind').addEventListener('change', function () { loadAssets(false); });
    var searchTimer;
    byId('wbAssetQuery').addEventListener('input', function () {
      clearTimeout(searchTimer); searchTimer = setTimeout(function () { if (active) loadAssets(false); }, 250);
    });
    byId('wbMoreAssets').addEventListener('click', function () { loadAssets(true); });
    byId('wbAddAsset').addEventListener('click', addSelected);
    byId('wbClearJobs').addEventListener('click', function () {
      jobs.forEach(function (value, id) { if (TERMINAL.has(value.job.state) || value.missing) jobs.delete(id); });
      persistJobs(); renderJobs();
    });
    root.querySelectorAll('[data-panel]').forEach(function (node) {
      if (node.tagName !== 'BUTTON') return;
      node.addEventListener('click', function () { switchPanel(node.dataset.panel); });
    });
    root.addEventListener('dragover', function (event) {
      if (event.dataTransfer.types.includes('Files')) { event.preventDefault(); root.classList.add('wb-dragging'); }
    });
    root.addEventListener('dragleave', function (event) { if (!root.contains(event.relatedTarget)) root.classList.remove('wb-dragging'); });
    root.addEventListener('drop', function (event) {
      if (!event.dataTransfer.files.length) return;
      event.preventDefault(); root.classList.remove('wb-dragging');
      if (!dialog) importFiles(Array.from(event.dataTransfer.files));
    });
    window.addEventListener('beforeunload', function (event) {
      if (dirty || saving || importing) { event.preventDefault(); event.returnValue = ''; }
    });
    mounted = true;
    renderReferences(); renderProject();
  }
  function switchPanel(name) {
    root.querySelector('.wb-workspace').dataset.panel = name;
    root.querySelectorAll('button[data-panel]').forEach(function (node) { node.setAttribute('aria-pressed', String(node.dataset.panel === name)); });
  }
  function changed() { if (!saving) { dirty = true; renderProject(); } }
  function renderProject() {
    byId('wbSaveState').textContent = saving ? '正在保存…' : conflict ? '保存冲突 · 草稿保留' : dirty ? '有未保存更改' : project ? '已保存' : '尚未保存';
    byId('wbSaveState').classList.toggle('is-dirty', dirty);
    byId('wbProjectID').textContent = project ? project.project_id : '未保存';
    byId('wbRevision').textContent = project ? String(project.revision) : '—';
    ['wbSave', 'wbSaveAs', 'wbNew', 'wbOpen', 'wbProjectTitle', 'wbProfile', 'wbReload', 'wbConflictSaveAs'].forEach(function (id) { byId(id).disabled = saving; });
    byId('wbConflict').hidden = !conflict;
    renderAddState();
  }
  function renderAddState() {
    var exists = selected && refs.some(function (ref) { return ref.asset_id === selected.asset_id; });
    byId('wbAddAsset').disabled = saving || !selected || selected.state !== 'ready' || !!exists || unavailable.has(selected.asset_id);
    byId('wbAddAsset').textContent = exists ? '已在工程中' : '加入工程';
  }
  function newProject() {
    if (saving || (dirty && !window.confirm('放弃未保存草稿并新建工程？'))) return;
    project = null; refs = []; dirty = false; conflict = false; unavailable.clear();
    selection++; selected = null; clearPreview(); renderDetails();
    latestProject = ''; remember('project', []);
    byId('wbProjectTitle').value = '未命名工程'; byId('wbProfile').value = 'landscape_1080p_30';
    renderAssets();
    renderReferences(); renderProject(); announce('');
  }
  function rememberProject() {
    latestProject = project.project_id; remember('project', [latestProject]);
  }
  async function saveProject(asCopy) {
    if (saving) return;
    var title = byId('wbProjectTitle').value.trim();
    if (!title || title.length > 200 || /[\u0000-\u001f\u007f]/.test(title)) { announce('请输入有效工程名称（1–200 字）。', true); return; }
    saving = true; renderProject(); renderReferences();
    var target = project, wantedRefs = structuredClone(refs), wantedProfile = profile(byId('wbProfile').value);
    var wantedTracks = project ? structuredClone(project.tracks) : null;
    try {
      if (!target || asCopy) {
        target = await json('/projects', { method: 'POST', json: { title: title, output_profile: wantedProfile, schema_version: project ? project.schema_version : 1 } });
        if (!asCopy) { project = target; rememberProject(); }
      }
      var document = Object.assign({}, target, { title: title, output_profile: wantedProfile, asset_refs: wantedRefs, tracks: wantedTracks || target.tracks });
      var saved = await json('/projects/' + target.project_id, { method: 'PUT', json: { expected_revision: target.revision, document: document } });
      project = saved; refs = structuredClone(saved.asset_refs); dirty = false; conflict = false; rememberProject();
      byId('wbProjectTitle').value = saved.title;
      announce(asCopy ? '工程已另存。' : '工程已保存。');
    } catch (error) {
      dirty = true;
      if (error.code === 'conflict' || error.code === 'network') conflict = !!project;
      report(error);
    } finally { saving = false; renderProject(); renderReferences(); }
  }
  async function loadProject(id) {
    if (saving) return;
    saving = true; renderProject();
    try {
      var loaded = await json('/projects/' + id);
      project = loaded; refs = structuredClone(loaded.asset_refs); dirty = false; conflict = false; rememberProject();
      byId('wbProjectTitle').value = loaded.title; byId('wbProfile').value = loaded.output_profile.profile_id;
      selection++; selected = null; clearPreview(); renderDetails(); unavailable.clear();
      renderAssets(); renderReferences(); announce('工程已载入。');
      checkReferences(loaded.project_id, loaded.revision);
    } catch (error) { report(error); }
    finally { saving = false; renderProject(); }
  }
  async function checkReferences(projectID, revision) {
    // Keep validation sequential: opening a project must not fan out native probes.
    var checkRefs = refs.slice();
    for (var ref of checkRefs) {
      if (!active || !project || project.project_id !== projectID || project.revision !== revision) return;
      try {
        var asset = await json('/assets/' + ref.asset_id);
        if (!active || !project || project.project_id !== projectID || project.revision !== revision) return;
        if (asset.content_sha256 !== ref.digest || asset.kind !== ref.kind) unavailable.set(ref.asset_id, '素材内容已变化');
      } catch (error) {
        if (!active || !project || project.project_id !== projectID || project.revision !== revision) return;
        if (error.code === 'auth_required') { report(error); return; }
        unavailable.set(ref.asset_id, error.code === 'not_found' ? '素材缺失' : '暂不可用');
      }
      if (project && project.project_id === projectID && project.revision === revision) { renderReferences(); renderAddState(); }
    }
  }
  function renderReferences() {
    var list = byId('wbReferences'); list.replaceChildren();
    byId('wbRefCount').textContent = String(refs.length);
    byId('wbProjectSummary').textContent = refs.length ? refs.length + ' 项素材引用' : '尚未添加素材';
    if (!refs.length) { list.append(element('p', 'wb-muted', '工程素材为空')); return; }
    refs.forEach(function (ref, index) {
      var item = element('div', 'wb-reference');
      var choose = button('', function () { selectAsset(ref.asset_id); switchPanel('preview'); }, 'wb-reference-select');
      choose.append(element('span', 'wb-kind-tag', LABELS[ref.kind]), element('span', 'wb-reference-id', ref.asset_id));
      choose.title = '预览 ' + ref.asset_id;
      item.append(choose);
      if (unavailable.has(ref.asset_id)) item.append(element('span', 'wb-missing', unavailable.get(ref.asset_id)));
      var remove = button('×', function () {
        if (saving) return;
        refs.splice(index, 1); changed(); renderReferences(); renderAddState();
      }, 'wb-icon-button');
      remove.setAttribute('aria-label', '从工程移除 ' + ref.asset_id); remove.title = '从工程移除引用'; remove.disabled = saving;
      item.append(remove); list.append(item);
    });
  }
  function addSelected() {
    if (saving || !selected || selected.state !== 'ready' || unavailable.has(selected.asset_id) ||
        refs.some(function (ref) { return ref.asset_id === selected.asset_id; })) {
      renderAddState();
      return;
    }
    refs.push({ asset_id: selected.asset_id, kind: selected.kind, digest: selected.content_sha256 });
    changed(); renderReferences(); renderAddState(); announce('素材已加入工程，尚未保存。');
  }
  async function loadAssets(append) {
    var token = ++listing;
    var query = new URLSearchParams({ limit: '20' });
    if (byId('wbAssetKind').value) query.set('kind', byId('wbAssetKind').value);
    if (byId('wbAssetQuery').value.trim()) query.set('query', byId('wbAssetQuery').value.trim());
    if (append && nextCursor) query.set('cursor', nextCursor);
    byId('wbMoreAssets').disabled = true;
    if (!append) { assets = []; byId('wbAssetList').replaceChildren(element('p', 'wb-muted', '正在加载素材…')); }
    try {
      var result = await json('/assets?' + query);
      if (!active || token !== listing) return;
      assets = append ? assets.concat(result.items) : result.items; nextCursor = result.next_cursor;
      renderAssets(); byId('wbMoreAssets').hidden = !nextCursor;
    } catch (error) {
      if (token !== listing) return;
      if (!append) byId('wbAssetList').replaceChildren(element('p', 'wb-error-text', message(error)));
      report(error);
    } finally { if (token === listing) byId('wbMoreAssets').disabled = false; }
  }
  function renderAssets() {
    var list = byId('wbAssetList'); list.replaceChildren();
    if (!assets.length) { list.append(element('p', 'wb-muted wb-empty-list', '暂无匹配素材')); return; }
    assets.forEach(function (asset) {
      var item = button('', function () { selectAsset(asset.asset_id); switchPanel('preview'); }, 'wb-asset');
      item.dataset.assetId = asset.asset_id; item.setAttribute('aria-pressed', String(selected && selected.asset_id === asset.asset_id));
      var icon = element('span', 'wb-media-symbol ' + asset.kind, asset.kind === 'image' ? '▧' : asset.kind === 'video' ? '▷' : '♫');
      icon.setAttribute('aria-hidden', 'true');
      var info = element('span', 'wb-asset-info');
      info.append(element('span', 'wb-asset-title', LABELS[asset.kind] + ' · ' + asset.metadata.format.toUpperCase()),
        element('span', 'wb-asset-id', asset.asset_id), element('span', 'wb-muted', size(asset.byte_length)));
      item.append(icon, info); item.title = asset.asset_id; list.append(item);
    });
  }
  function clearPreview() {
    if (previewAbort) previewAbort.abort();
    previewAbort = null;
    if (root) {
      var media = byId('wbPreview').querySelector('video, audio');
      if (media) { media.pause(); media.removeAttribute('src'); media.load(); }
      byId('wbPreview').replaceChildren();
      byId('wbPreviewActions').replaceChildren();
    }
    if (previewURL) URL.revokeObjectURL(previewURL);
    previewURL = null;
  }
  async function selectAsset(id, useProxy) {
    clearPreview();
    var token = ++selection, controller = new AbortController(); previewAbort = controller;
    selected = null; renderAddState(); renderDetails();
    byId('wbPreviewKind').textContent = '正在加载';
    byId('wbPreview').append(element('p', 'wb-preview-message', '正在读取素材…'));
    try {
      var asset = await json('/assets/' + id, { signal: controller.signal });
      if (!active || token !== selection) return;
      var reference = refs.find(function (ref) { return ref.asset_id === id; });
      if (reference && (reference.digest !== asset.content_sha256 || reference.kind !== asset.kind)) {
        unavailable.set(id, '素材内容已变化'); renderReferences(); throw failure('conflict');
      }
      selected = asset; unavailable.delete(id); renderAssets(); renderDetails(); renderAddState();
      byId('wbPreviewKind').textContent = LABELS[asset.kind];
      var path = '/assets/' + id + (useProxy ? '/proxy' : '/content');
      if (!useProxy && asset.kind === 'video' && (asset.byte_length > MAX_PREVIEW || asset.metadata.video_codec !== 'h264')) {
        try { await displayMedia(asset, '/assets/' + id + '/proxy', controller, token); }
        catch (error) {
          if (error.code !== 'not_found' && error.code !== 'preview_limit') throw error;
          await displayThumbnail(asset, controller, token);
        }
        return;
      }
      if (asset.byte_length > MAX_PREVIEW && asset.kind === 'audio') throw failure('preview_limit');
      await displayMedia(asset, path, controller, token);
    } catch (error) {
      if (token !== selection || error.name === 'AbortError') return;
      byId('wbPreview').replaceChildren(element('p', 'wb-preview-message', message(error)));
      if (error.code === 'not_found' || error.code === 'conflict') {
        unavailable.set(id, error.code === 'conflict' ? '素材内容已变化' : '素材缺失');
        renderReferences();
        renderAddState();
      }
      if (selected && selected.kind === 'video') proxyAction(selected);
      if (error.code === 'auth_required') report(error);
    }
  }
  async function displayMedia(asset, path, controller, token) {
    var response = await request(path, { signal: controller.signal });
    var blob = await boundedBlob(response, MAX_PREVIEW);
    if (!active || token !== selection) return;
    previewURL = URL.createObjectURL(blob);
    var media = element(asset.kind === 'image' ? 'img' : asset.kind, 'wb-preview-media');
    media.src = previewURL;
    if (asset.kind === 'image') media.alt = '素材预览';
    else { media.controls = true; media.preload = 'metadata'; if (asset.kind === 'video') { media.playsInline = true; media.muted = true; } }
    media.addEventListener('error', function () {
      if (token !== selection) return;
      byId('wbPreviewActions').replaceChildren(element('span', 'wb-error-text', '浏览器无法直接播放此素材。'));
      if (asset.kind === 'video') proxyAction(asset);
    });
    byId('wbPreview').replaceChildren(media);
    if (asset.kind === 'video' && !path.endsWith('/proxy')) proxyAction(asset);
  }
  async function displayThumbnail(asset, controller, token) {
    var blob = await boundedBlob(await request('/assets/' + asset.asset_id + '/thumbnail', { signal: controller.signal }), 4 * 1024 * 1024);
    if (!active || token !== selection) return;
    previewURL = URL.createObjectURL(blob);
    var img = element('img', 'wb-preview-media'); img.src = previewURL; img.alt = '视频缩略图';
    byId('wbPreview').replaceChildren(img); proxyAction(asset);
  }
  function proxyAction(asset) {
    if (byId('wbPreviewActions').querySelector('#wbProxy')) return;
    var prepare = button('准备兼容预览', async function () {
      prepare.disabled = true;
      try {
        var result = await json('/assets/' + asset.asset_id + '/proxy', { method: 'POST', headers: { 'X-Request-ID': requestID() } });
        trackJob(result); announce('本地预览任务已创建。');
      } catch (error) { report(error); prepare.disabled = false; }
    });
    prepare.id = 'wbProxy'; byId('wbPreviewActions').append(prepare);
  }
  function renderDetails() {
    var details = byId('wbSelectedDetails'); details.replaceChildren();
    if (!selected) { details.append(element('p', 'wb-muted', '未选择素材')); return; }
    var metadata = selected.metadata, dl = element('dl', 'wb-metadata');
    var entries = [['类型', LABELS[selected.kind]], ['格式', metadata.format.toUpperCase()], ['大小', size(selected.byte_length)]];
    if (metadata.width) entries.push(['尺寸', metadata.width + ' × ' + metadata.height]);
    if (metadata.duration_us) entries.push(['时长', (metadata.duration_us / 1000000).toFixed(2) + ' 秒']);
    if (metadata.channels) entries.push(['声道', String(metadata.channels)]);
    entries.push(['来源', selected.origin === 'library' ? 'GenBox 图库' : '外部导入']);
    entries.forEach(function (entry) { dl.append(element('dt', '', entry[0]), element('dd', '', entry[1])); });
    details.append(dl);
  }
  function importFiles(files) {
    if (importing || !files.length) return;
    if (files.length > 10 || files.reduce(function (sum, file) { return sum + file.size; }, 0) > 1024 * 1024 * 1024) {
      announce('每次最多导入 10 个文件，总大小不超过 1 GB。', true); return;
    }
    var local = ['localhost', '127.0.0.1', '[::1]', '::1'].includes(location.hostname);
    if (!local) {
      var body = showDialog('导入到当前 GenBox');
      body.append(element('p', '', '这些文件将传输到当前 GenBox 主机 ' + location.host + '，不是上传到 AI 模型。'));
      body.append(button('确认传输', function () { closeDialog(); submitImport(files); }, 'wb-primary'));
    } else submitImport(files);
  }
  async function submitImport(files) {
    if (importing) return;
    importing = true; byId('wbImport').disabled = true;
    var form = new FormData(); form.append('request_id', requestID());
    files.forEach(function (file) { form.append('files', file); });
    announce('正在传输并校验素材…');
    try {
      var result = await json('/imports', { method: 'POST', body: form, headers: { Prefer: 'respond-async' } });
      trackJob(result, files.map(function (file) { return file.name; }));
      announce('导入已受理，可在本地任务中查看结果。');
      if (TERMINAL.has(result.job.state)) loadAssets(false);
    } catch (error) { report(error); }
    finally { importing = false; byId('wbImport').disabled = false; }
  }
  function persistJobs() {
    rememberedJobs = Array.from(jobs.keys()).filter(function (id) { return /^job_[0-9a-f]{64}$/.test(id); }).slice(-12);
    remember('jobs', rememberedJobs);
  }
  function trackJob(result, names) {
    var previous = jobs.get(result.job.job_id);
    jobs.set(result.job.job_id, Object.assign({}, result, { names: names || (previous && previous.names) || [] }));
    persistJobs(); renderJobs(); schedulePoll();
  }
  function renderJobs() {
    var list = byId('wbJobList'); list.replaceChildren();
    byId('wbJobCount').textContent = String(jobs.size);
    if (!jobs.size) { list.append(element('p', 'wb-muted', '暂无任务')); return; }
    Array.from(jobs.values()).reverse().forEach(function (entry) {
      var job = entry.job, row = element('div', 'wb-job');
      row.dataset.jobId = job.job_id;
      var label = element('div', 'wb-job-heading');
      label.append(element('strong', '', LABELS[job.operation] || '本地任务'));
      var elapsed = Math.max(0, Math.floor(((TERMINAL.has(job.state) ? Date.parse(job.updated_at) : Date.now()) - Date.parse(job.created_at)) / 1000));
      label.append(element('span', entry.error ? 'wb-error-text' : 'wb-muted', entry.error ? message(entry.error) : (LABELS[job.state] || job.state) + ' · ' + (LABELS[job.stage] || job.stage) + (Number.isFinite(elapsed) ? ' · ' + elapsed + ' 秒' : '')));
      row.append(label);
      if (!TERMINAL.has(job.state) && !entry.missing) {
        var cancel = button('取消', async function () {
          cancel.disabled = true;
          try { trackJob(await json('/jobs/' + job.job_id + '/cancel', { method: 'POST' })); }
          catch (error) { report(error); cancel.disabled = false; }
        });
        row.append(cancel);
      }
      (entry.files || []).forEach(function (file) {
        var name = entry.names[file.index] || '文件 ' + (file.index + 1);
        row.append(element('div', file.error ? 'wb-file-result wb-error-text' : 'wb-file-result wb-muted',
          name + ' · ' + (file.error ? message(file.error) : file.state === 'ready' ? '已导入' : '未导入')));
      });
      list.append(row);
    });
  }
  function schedulePoll() {
    clearTimeout(timer);
    if (active && Array.from(jobs.values()).some(function (entry) { return !TERMINAL.has(entry.job.state) && !entry.missing; })) {
      timer = setTimeout(pollJobs, 1400);
    }
  }
  async function pollJobs() {
    clearTimeout(timer);
    var epoch = generation, changedAssets = false;
    for (var [id, entry] of jobs) {
      if (!active || epoch !== generation) return;
      if (TERMINAL.has(entry.job.state) || entry.missing) continue;
      try {
        var result = await json('/jobs/' + id);
        if (!active || epoch !== generation) return;
        jobs.set(id, Object.assign({}, result, { names: entry.names || [] }));
        if (TERMINAL.has(result.job.state)) {
          changedAssets = true;
          if (result.job.state === 'succeeded' && result.job.operation === 'proxy' && selected && result.job.asset_ids.includes(selected.asset_id)) selectAsset(selected.asset_id, true);
        }
      } catch (error) {
        if (error.code === 'auth_required') { report(error); return; }
        entry.error = error;
        if (error.code === 'job_not_found' || error.code === 'not_found') entry.missing = true;
      }
    }
    renderJobs();
    if (changedAssets) loadAssets(false);
    schedulePoll();
  }
  function showDialog(title) {
    closeDialog();
    dialogFocus = document.activeElement;
    dialog = element('dialog', 'wb-dialog');
    var header = element('div', 'wb-dialog-header');
    var heading = element('h2', '', title); heading.id = 'wbDialogTitle'; dialog.setAttribute('aria-labelledby', heading.id);
    var close = button('×', closeDialog, 'wb-icon-button'); close.setAttribute('aria-label', '关闭'); close.title = '关闭';
    header.append(heading, close);
    var body = element('div', 'wb-dialog-body');
    dialog.append(header, body); root.append(dialog);
    dialog.addEventListener('cancel', function (event) { event.preventDefault(); closeDialog(); });
    dialog.addEventListener('click', function (event) {
      if (event.target !== dialog) return;
      var box = dialog.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) closeDialog();
    });
    dialog.showModal();
    return body;
  }
  function closeDialog() {
    if (!dialog) return;
    if (dialogCleanup) dialogCleanup();
    dialogCleanup = null;
    dialog.close(); dialog.remove(); dialog = null;
    if (dialogFocus && dialogFocus.isConnected) dialogFocus.focus();
    dialogFocus = null;
  }
  function openProjectDialog() {
    var body = showDialog('打开工程');
    var label = element('label', 'wb-field-label', '工程 ID'); label.htmlFor = 'wbOpenID';
    var input = element('input'); input.id = 'wbOpenID'; input.placeholder = 'prj_…'; input.value = latestProject;
    input.autocomplete = 'off'; input.spellcheck = false; input.maxLength = 36;
    var error = element('p', 'wb-error-text'); error.setAttribute('role', 'status');
    var open = button('打开工程', function () {
      var id = input.value.trim();
      if (!/^prj_[0-9a-f]{32}$/.test(id)) { error.textContent = '请输入完整有效的工程 ID。'; return; }
      if (dirty && !window.confirm('放弃未保存草稿并打开此工程？')) return;
      closeDialog(); loadProject(id);
    }, 'wb-primary');
    body.append(label, input, error, open);
    input.addEventListener('keydown', function (event) { if (event.key === 'Enter') open.click(); });
    input.focus();
  }
  function openAuthDialog() {
    var body = showDialog('工作台身份验证'), ownDialog = dialog;
    var label = element('label', 'wb-field-label', '管理员密钥'); label.htmlFor = 'wbAuthKey';
    var input = element('input'); input.id = 'wbAuthKey'; input.type = 'password';
    input.autocomplete = 'off'; input.spellcheck = false; input.maxLength = 4096;
    var status = element('p', 'wb-error-text'); status.setAttribute('role', 'status');
    var controller, timeout;
    var login = button('验证并登录', async function () {
      if (login.disabled) return;
      var candidate = input.value.trim();
      if (!candidate) { status.textContent = '请输入管理员密钥。'; input.focus(); return; }
      input.value = ''; input.disabled = true; login.disabled = true; status.textContent = '正在验证…';
      controller = new AbortController();
      timeout = setTimeout(function () { controller.abort(); }, 20000);
      try {
        var response = await fetch(API + '/assets?limit=1', {
          headers: { 'X-Admin-Key': candidate }, cache: 'no-store', credentials: 'same-origin', signal: controller.signal
        });
        if (response.body) await response.body.cancel();
        if (dialog !== ownDialog) return;
        if (!response.ok) throw failure(response.status === 401 || response.status === 403 ? 'auth_required' : 'internal');
        window._adminKey = candidate;
        closeDialog(); connect();
      } catch (error) {
        if (dialog !== ownDialog) return;
        status.textContent = error.name === 'AbortError' ? '验证超时，请重试。' : error.code ? message(error) : message(failure('network'));
        input.disabled = false; login.disabled = false; input.focus();
      } finally { candidate = ''; clearTimeout(timeout); }
    }, 'wb-primary');
    input.addEventListener('keydown', function (event) { if (event.key === 'Enter') login.click(); });
    body.append(label, input, status, login);
    dialogCleanup = function () {
      input.value = ''; clearTimeout(timeout);
      if (controller) controller.abort();
    };
    input.focus();
  }
  function openLibrary() {
    var body = showDialog('GenBox 图库');
    var ownDialog = dialog, controller = new AbortController(), token = 0, previewToken = 0, cursor = null;
    var currentCandidate = null, candidateDigest = null, candidateURL = null, candidateController = null, registering = false;
    var filters = element('div', 'wb-filters');
    var kind = element('select'); kind.id = 'wbLibraryKind'; kind.setAttribute('aria-label', '图库类型');
    [['', '全部类型'], ['image', '图片'], ['video', '视频']].forEach(function (value) {
      var option = element('option', '', value[1]); option.value = value[0]; kind.append(option);
    });
    var query = element('input'); query.type = 'search'; query.maxLength = 128; query.placeholder = '搜索图库 ID'; query.setAttribute('aria-label', '搜索图库 ID');
    var search = button('搜索', function () { list(false); });
    filters.append(kind, query, search);
    var layout = element('div', 'wb-library-layout'), listing = element('div', 'wb-library-list'), preview = element('div', 'wb-library-preview');
    preview.append(element('p', 'wb-muted', '未选择素材'));
    var status = element('p', 'wb-muted'); status.setAttribute('role', 'status');
    var more = button('加载更多', function () { list(true); }); more.hidden = true;
    var register = button('导入所选素材', async function () {
      if (registering || !currentCandidate || !candidateDigest) return;
      registering = true; register.disabled = true;
      listing.setAttribute('aria-busy', 'true');
      try {
        var result = await json('/library', { method: 'POST', headers: { 'X-Request-ID': requestID() }, json: Object.assign({}, currentCandidate, { expected_sha256: candidateDigest }) });
        trackJob(result); loadAssets(false);
        var files = Array.isArray(result.files) ? result.files : [];
        var ready = files.filter(function (file) { return file && file.state === 'ready' && file.asset_id; });
        var failed = files.filter(function (file) { return file && file.error; });
        if (result.job && result.job.state === 'succeeded' && ready.length) {
          if (dialog === ownDialog) closeDialog();
          announce('图库素材已导入。');
        } else if (ready.length) {
          status.textContent = '素材已注册，但清理仍未完成；请查看本地任务状态。';
          register.disabled = !candidateDigest;
          announce('图库素材已注册，任务仍有待处理状态。', true);
        } else {
          var detail = failed.length ? message(failed[0].error) : '图库素材未完成导入，请检查本地任务。';
          status.textContent = detail;
          register.disabled = !candidateDigest;
          announce(detail, true);
        }
      } catch (error) {
        if (dialog !== ownDialog) return;
        status.textContent = message(error);
        if (error.code === 'conflict') { candidateDigest = null; status.textContent = '源素材已变化，请重新选择并确认预览。'; }
        register.disabled = !candidateDigest;
      } finally {
        registering = false;
        listing.removeAttribute('aria-busy');
        if (dialog === ownDialog) register.disabled = !candidateDigest;
      }
    }, 'wb-primary');
    register.id = 'wbLibraryRegister'; register.disabled = true;
    layout.append(listing, preview); body.append(filters, layout, more, status, register);
    function clearCandidate() {
      previewToken++; currentCandidate = null; candidateDigest = null; register.disabled = true;
      if (candidateController) candidateController.abort();
      candidateController = null;
      if (candidateURL) URL.revokeObjectURL(candidateURL);
      candidateURL = null;
      preview.replaceChildren(element('p', 'wb-muted', '未选择素材'));
    }
    async function choose(candidate, node) {
      if (registering) return;
      clearCandidate(); var myToken = previewToken;
      currentCandidate = { library_kind: candidate.library_kind, library_item_id: candidate.library_item_id };
      candidateController = new AbortController();
      listing.querySelectorAll('button').forEach(function (item) { item.setAttribute('aria-pressed', String(item === node)); });
      preview.replaceChildren(element('p', 'wb-muted', '正在校验预览…')); status.textContent = '';
      try {
        var response = await request('/library/preview', { method: 'POST', json: currentCandidate, signal: candidateController.signal });
        var digest = response.headers.get('X-Content-SHA256');
        var blob = await boundedBlob(response, 4 * 1024 * 1024);
        if (dialog !== ownDialog || myToken !== previewToken) return;
        if (!/^sha256:[0-9a-f]{64}$/.test(digest || '')) throw failure('internal');
        candidateURL = URL.createObjectURL(blob); candidateDigest = digest;
        var img = element('img'); img.src = candidateURL; img.alt = '图库候选预览';
        preview.replaceChildren(img, element('span', 'wb-library-id', candidate.library_item_id));
        register.disabled = false;
      } catch (error) {
        if (myToken !== previewToken || dialog !== ownDialog || error.name === 'AbortError') return;
        preview.replaceChildren(element('p', 'wb-error-text', message(error))); candidateDigest = null;
      }
    }
    async function list(append) {
      if (registering) return;
      var myToken = ++token;
      if (!append) { clearCandidate(); listing.replaceChildren(); }
      var params = new URLSearchParams({ limit: '20' });
      if (kind.value) params.set('kind', kind.value);
      if (query.value.trim()) params.set('query', query.value.trim());
      if (append && cursor) params.set('cursor', cursor);
      status.textContent = '正在读取图库…'; more.disabled = true;
      try {
        var result = await json('/library/candidates?' + params, { signal: controller.signal });
        if (dialog !== ownDialog || myToken !== token) return;
        cursor = result.next_cursor; more.hidden = !cursor;
        result.items.forEach(function (candidate) {
          var item = button('', function () { choose(candidate, item); }, 'wb-library-item');
          item.setAttribute('aria-pressed', 'false');
          item.append(element('span', 'wb-kind-tag', LABELS[candidate.library_kind]),
            element('span', 'wb-library-id', candidate.library_item_id), element('span', 'wb-muted', size(candidate.byte_length)));
          listing.append(item);
        });
        status.textContent = listing.children.length ? '' : '暂无匹配素材';
      } catch (error) {
        if (dialog === ownDialog && myToken === token && error.name !== 'AbortError') status.textContent = message(error);
      } finally { more.disabled = false; }
    }
    kind.addEventListener('change', function () { list(false); });
    query.addEventListener('keydown', function (event) { if (event.key === 'Enter') list(false); });
    dialogCleanup = function () { controller.abort(); clearCandidate(); };
    list(false);
  }
  async function connect() {
    if (!active || connecting) return;
    var epoch = generation;
    byId('wbAuth').hidden = true;
    connecting = true;
    try {
      announce('');
      await loadAssets(false);
      if (!active || epoch !== generation) return;
      if (!project && latestProject && !dirty) await loadProject(latestProject);
      rememberedJobs.forEach(function (id) {
        if (!jobs.has(id)) jobs.set(id, { job: { job_id: id, operation: 'import', state: 'preparing', stage: 'lookup' }, files: [], names: [] });
      });
      renderJobs(); pollJobs();
    } finally {
      connecting = false;
      if (active && epoch !== generation) connect();
    }
  }
  function enter() {
    mount();
    if (!root) return;
    active = true; generation++;
    connect();
    if (selected) selectAsset(selected.asset_id);
  }
  function leave() {
    active = false; generation++; listing++; selection++;
    clearTimeout(timer); closeDialog(); clearPreview();
  }
  window.addEventListener('pagehide', function () { if (mounted) leave(); });
  window.addEventListener('genbox-authenticated', function () { if (active) connect(); });
  window.genboxWorkbench = { enter: enter, leave: leave };
})();
