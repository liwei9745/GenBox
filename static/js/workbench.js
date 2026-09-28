/* Independent asset/project workspace and bounded auxiliary source preparation. */
(function () {
  'use strict';
  var API = '/api/video-workbench';
  var STORAGE = 'genbox.workbench.v1.';
  var MAX_PREVIEW = 64 * 1024 * 1024;
  var TERMINAL = new Set(['succeeded', 'failed', 'cancelled', 'interrupted']);
  var EXPORT_STATES = new Set(['queued', 'preparing', 'running', 'finalizing', 'cancel_requested', 'succeeded', 'failed', 'cancelled', 'interrupted']);
  var LABELS = { image: '图片', video: '视频', audio: '音频', preparing: '准备中', queued: '排队中',
    running: '处理中', succeeded: '已完成', failed: '失败', cancelled: '已取消', interrupted: '已中断',
    admission: '检查请求', staging: '暂存', probe: '校验媒体', publish: '保存素材', proxy: '准备预览',
    worker: '本地处理', cleanup: '清理暂存', import: '导入', library: '图库导入',
    export: '本地导出', finalizing: '收尾中', cancel_requested: '取消中', render: '生成成片',
    preflight: '导出检查', recovery: '恢复检查', cancel: '取消', lookup: '读取记录' };
  var ERRORS = { auth_required: '请登录后重试。工作台需要管理员身份。',
    not_found: '素材或工程不存在，原有工程引用仍会保留。', job_not_found: '任务记录不存在。',
    conflict: '服务器状态已变化。请检查后重试，不会自动覆盖或重新提交。',
    dependency_missing: '本地媒体工具不可用，请检查 FFmpeg 和 ffprobe。',
    media_corrupt: '素材未通过媒体校验。', unsupported_media: '暂不支持此素材格式。',
    asset_too_large: '素材超过大小限制。', dimension_limit: '素材尺寸超过限制。',
    duration_limit: '素材时长超过限制。', disk_space: '媒体暂存空间不足。',
    forbidden: '当前身份无权访问。', network: '连接未完成；结果可能已保存，请先检查服务器状态。',
    preview_limit: '素材超过浏览器预览上限。', probe_timeout: '媒体校验超时。',
    unsupported_capability: '此操作尚不受支持。', internal: '本地处理未完成，请检查任务状态。',
    invalid_result: '导出结果未通过校验。', cleanup_pending: '清理尚未完成，任务仍在收尾。',
    invalid_request: '工程或请求未满足导出要求，请检查已保存的片段。',
    storage_unavailable: '无法保留导出请求记录，请允许本地存储后重试。' };
  var root, timer, dialog, dialogCleanup, dialogFocus, previewAbort, previewURL;
  var active = false, mounted = false, generation = 0, selection = 0, listing = 0, connecting = false;
  var project = null, refs = [], dirty = false, saving = false, conflict = false, importing = false;
  var assets = [], nextCursor = null, selected = null, unavailable = new Map(), jobs = new Map();
  var tracks = emptyTracks(), clipSelection = null, previewClip = null;
  var previewView = { zoom: 1, anchorX: .5, anchorY: .5, anchorSet: false, anchorMode: false };
  var undoStack = [], redoStack = [], lastDraft = null, draftEpoch = 0, editing = false;
  var manualToolsAutoOpened = false, taskCenterAutoOpened = false;
  var rememberedJobs = readIDs('jobs', /^job_[0-9a-f]{64}$/);
  var rememberedExports = readIDs('exports', /^exp_[0-9a-f]{32}$/);
  var pendingIDs = readIDs('exportPending', /^(?:pln|req)_[0-9a-f]{32}$/);
  var pendingExport = pendingIDs.length === 2 && /^pln_/.test(pendingIDs[0]) && /^req_/.test(pendingIDs[1]) ?
    { plan_id: pendingIDs[0], idempotency_key: pendingIDs[1] } : null;
  var exportPlanning = false, exportSubmitting = false;
  var latestProject = readIDs('project', /^prj_[0-9a-f]{32}$/)[0] || '';
  var ai = { projectID: '', clipID: '', instruction: null, dirty: false, busy: false,
    epoch: 0, history: [], profiles: [], catalog: [], catalogRouting: null, catalogPreflight: null,
    mode: 'unavailable', loading: false,
    tasks: [], taskTimer: null, taskRead: 0, plan: null, context: '',
    candidates: [], candidateID: '', candidateIndex: -1, compareMode: 'both',
    stalePlan: false, compareEpoch: 0, compareAbort: null, compareURLs: [], readAbort: null, instructionRead: 0 };
  var AI_TERMINAL = new Set(['completed', 'failed', 'cancelled', 'upload_unknown', 'submission_unknown', 'interrupted']);
  var AI_STATES = { queued: '排队中', uploading: '准备输入', submitting: '提交中',
    running: '处理中', polling: '查询中', completed: '已完成', failed: '失败', cancelled: '已取消',
    upload_unknown: '输入状态未知', submission_unknown: '提交状态未知', interrupted: '已中断' };
  var AI_PRESETS = [['local_add', '局部添加'], ['local_remove', '局部移除'],
    ['local_replace', '局部替换'], ['attribute_change', '属性修改'],
    ['global_change', '全局修改'], ['complex_edit', '复杂编辑'], ['free_edit', '自由指令']];
  var AI_PROPERTIES = [['presence', '存在'], ['identity', '身份'], ['appearance', '外观'],
    ['clothing', '服装'], ['motion', '动作'], ['background', '背景'], ['lighting', '光照'],
    ['camera', '镜头'], ['style', '风格'], ['other', '其他']];
  var WORKSPACE_MODES = new Set(['a1', 'a2', 'd1', 'd2', 'e1']);
  var WORKBENCH_THEMES = new Set(['mica', 'cloud', 'pearl', 'sage', 'lilac', 'navy', 'arctic']);
  var WORKSPACE_DEFAULTS = {
    a1: { ai: 360, stage: 620 }, a2: { ai: 420, stage: 620 },
    d1: { ai: 340, stage: 590 }, d2: { ai: 500, stage: 610 },
    e1: { ai: 350, stage: 610 }
  };
  var workspaceMode = readWorkspaceMode(), workspacePrefs = readWorkspacePrefs();
  var workbenchTheme = readWorkbenchTheme(), e1Stage = 'source';

  function aiUnsaved() {
    return ai.busy || (ai.dirty && !window.confirm('放弃未保存的手工意图？'));
  }
  function aiNotice(text) { byId('wbAINotice').textContent = text; }
  function aiStopReads() {
    if (ai.readAbort) ai.readAbort.abort();
    ai.readAbort = new AbortController(); ai.instructionRead++; ai.loading = false;
  }
  function aiRead(path, options) {
    if (!ai.readAbort) ai.readAbort = new AbortController();
    return json(path, Object.assign({ signal: ai.readAbort.signal }, options || {}));
  }
  function aiInvalidate(markStale) {
    ai.epoch++;
    if (ai.plan) {
      if (markStale !== false) ai.stalePlan = true;
      ai.plan = null;
    }
    ai.catalogPreflight = null;
    if (byId('wbAIReview')) byId('wbAIReview').replaceChildren();
    if (byId('wbAICapabilitySummary')) byId('wbAICapabilitySummary').replaceChildren();
    aiClearComparison();
  }
  function aiEdited() {
    ai.dirty = true; aiInvalidate(); aiRender();
  }
  function aiRow(kind, value) {
    var row = element('div', 'wb-ai-row'), target = element('input'), prop = element('select');
    target.value = value && value.target || ''; target.maxLength = 256;
    target.placeholder = '对象'; target.setAttribute('aria-label', kind === 'changes' ? '修改对象' : '保留对象');
    AI_PROPERTIES.forEach(function (item) { prop.add(new Option(item[1], item[0])); });
    prop.value = value && value.property || 'appearance'; prop.setAttribute('aria-label', '属性');
    row.append(target, prop);
    if (kind === 'changes') {
      var text = element('input'); text.value = value && value.instruction || '';
      text.maxLength = 8000; text.placeholder = '修改要求'; text.setAttribute('aria-label', '修改要求'); row.append(text);
    }
    var remove = button('×', function () { row.remove(); aiEdited(); }, 'wb-icon-button');
    remove.title = '移除此项'; remove.setAttribute('aria-label', '移除此项'); row.append(remove);
    row.addEventListener('input', aiEdited); row.addEventListener('change', aiEdited);
    byId(kind === 'changes' ? 'wbAIChanges' : 'wbAIPreserve').append(row);
  }
  function aiRows(kind) {
    return Array.from(byId(kind === 'changes' ? 'wbAIChanges' : 'wbAIPreserve').children).map(function (row) {
      var inputs = row.querySelectorAll('input'), result = { target: inputs[0].value.trim(), property: row.querySelector('select').value };
      if (kind === 'changes') result.instruction = inputs[1].value.trim();
      return result;
    });
  }
  function aiSyncPresetShelf() {
    if (!byId('wbAIPresetShelf')) return;
    var current = byId('wbAIPreset').value;
    byId('wbAIPresetShelf').querySelectorAll('[data-ai-preset]').forEach(function (item) {
      item.setAttribute('aria-pressed', String(item.dataset.aiPreset === current));
    });
  }
  function aiFill(value) {
    ai.instruction = value || null; ai.dirty = false;
    byId('wbAIPreset').value = value ? value.preset_id : 'free_edit';
    aiSyncPresetShelf();
    byId('wbAIInstruction').value = value ? value.user_instruction : '';
    byId('wbAITarget').value = value ? value.target_description : '';
    byId('wbAIChanges').replaceChildren(); byId('wbAIPreserve').replaceChildren();
    (value ? value.changes : []).forEach(function (item) { aiRow('changes', item); });
    (value ? value.preserve : []).forEach(function (item) { aiRow('preserve', item); });
    aiInvalidate(); aiRender();
  }
  function aiClips() {
    return tracks.flatMap(function (track) { return track.clips; }).filter(function (clip) {
      return refs.some(function (ref) { return ref.asset_id === clip.asset_id && ref.kind === 'video'; });
    });
  }
  function aiClip() { return aiClips().find(function (clip) { return clip.clip_id === ai.clipID; }); }
  function aiRender() {
    if (!byId('wbAIClip')) return;
    var clips = aiClips(), select = byId('wbAIClip');
    select.replaceChildren(new Option('选择视频片段', ''));
    clips.forEach(function (clip, index) {
      select.add(new Option((index + 1) + ' · ' + seconds(clip.source_in_us) + '–' + seconds(clip.source_out_us) + ' 秒', clip.clip_id));
    });
    select.value = ai.clipID;
    var clip = aiClip(), clean = cleanExportProject();
    byId('wbAISource').textContent = clip ? clip.asset_id + ' · 源 ' + seconds(clip.source_in_us) + '–' + seconds(clip.source_out_us) + ' 秒' : '尚未选择视频片段';
    byId('wbAIOrigin').textContent = ai.dirty ? '手工填写 · 未保存' :
      ai.instruction ? (ai.instruction.target_origin === 'manual' ? '手工填写 · 已保存' : '已审阅分析结果') : '手工填写';
    var choice = aiSelectionChoice(), profile = choice && choice.kind === 'profile' ? choice.profile : null;
    var catalog = choice && choice.kind === 'catalog' ? choice.entry : null;
    byId('wbAIAvailability').textContent = catalog ?
      '能力目录候选 · ' + catalog.availability + ' · ' + catalog.capability :
      ai.mode === 'offline_fixture' ? '隔离模拟测试 · 非真实 AI' : ai.mode === 'controlled_live' ?
      '受控分析准入 · 真实调用仍需单独授权' : 'AI 理解/编辑不可用';
    aiRenderCapabilitySummary(choice);
    byId('wbAISave').disabled = !clean || !clip || ai.busy || ai.loading;
    byId('wbAIRestore').disabled = !project || ai.busy || ai.loading;
    byId('wbAIRange').disabled = !clip || saving || editing || ai.busy;
    byId('wbAIPrepare').disabled = !selected || selected.kind !== 'video' || saving || editing || ai.busy;
    var ready = clean && !!clip && !!ai.instruction && !ai.dirty && !ai.busy && !ai.loading;
    byId('wbAIPreflight').disabled = !ready || (!profile && !catalog) ||
      (profile && ai.mode !== 'offline_fixture');
    byId('wbAIProfile').disabled = ai.busy;
    byId('wbAIParameters').disabled = ai.busy;
    byId('wbAIForm').disabled = ai.busy || ai.loading;
    byId('wbAIClip').disabled = ai.busy || ai.loading;
    var state = 'idle', stateText = '保存手工意图后可预检';
    if (!clean) { state = 'blocked'; stateText = '工程尚未保存，不能保存意图或预检'; }
    else if (ai.loading) { state = 'working'; stateText = '正在读取意图记录'; }
    else if (ai.stalePlan) { state = 'stale'; stateText = '输入已变化，旧确认已失效；请保存后重新预检'; }
    else if (!clip) { state = 'blocked'; stateText = '请选择视频片段'; }
    else if (ai.dirty) { state = 'draft'; stateText = '手工意图有未保存修改'; }
    else if (!ai.instruction) { state = 'idle'; stateText = '保存手工意图后可预检'; }
    else if (!choice && (!ai.profiles.length || ai.mode === 'unavailable')) {
      state = 'unavailable'; stateText = '当前没有可用 AI 能力；手工意图已安全保存';
    } else if (!profile && !catalog) { state = 'idle'; stateText = '选择模型与独立能力后可预检'; }
    else if (catalog) { state = 'ready'; stateText = '已选择目录候选，可以执行该模型的离线预检'; }
    else if (ai.mode !== 'offline_fixture') {
      state = 'unavailable'; stateText = '受控能力未获本次浏览器提交许可';
    } else if (ready) { state = 'ready'; stateText = '上下文一致，可以执行离线能力预检'; }
    byId('wbAIDraftState').dataset.state = state;
    byId('wbAIDraftState').textContent = stateText;
    renderE1Guide();
  }
  function aiSync() {
    if (!byId('wbAIClip')) return;
    var id = project ? project.project_id : '';
    var switched = ai.projectID !== id;
    if (switched) {
      aiStopReads();
      ai.projectID = id; ai.clipID = ''; ai.history = []; aiFill(null);
      clearTimeout(ai.taskTimer); ai.taskRead++; ai.tasks = []; aiRenderTasks();
    }
    // Transient save/render flags must not cancel a refresh restore. Durable
    // project revision, timeline and draft state are the actual plan binding.
    var context = JSON.stringify([id, project && project.revision, tracks, dirty]);
    if (ai.context !== context) { ai.context = context; aiInvalidate(); }
    aiRender();
    if (switched && active && id) aiRestore(false);
  }
  async function aiHistory(kind, signal) {
    var items = [], cursor = null, path = '/ai/projects/' + ai.projectID + '/history';
    do {
      var options = { method: 'POST', json: { kind: kind, cursor: cursor, limit: 50 } };
      if (signal) options.signal = signal;
      var result = await aiRead(path, options);
      items.push(...result.items); cursor = result.next_cursor;
    } while (cursor);
    return items;
  }
  async function aiRestore(explicit) {
    if (!project || ai.busy || ai.loading || (explicit && aiUnsaved())) return;
    var pid = project.project_id, epoch = ++ai.epoch, reading = ++ai.instructionRead;
    ai.loading = true; aiRender();
    try {
      var entries = await aiHistory('instructions');
      if (!active || epoch !== ai.epoch || ai.projectID !== pid) return;
      ai.history = entries;
      var choice = byId('wbAIHistory'); choice.replaceChildren(new Option('已保存意图', ''));
      entries.slice().reverse().forEach(function (entry, index) { choice.add(new Option('意图 ' + (entries.length - index) + ' · v' + entry.revision, entry.id)); });
      var latest = entries[entries.length - 1];
      if (latest) {
        var value = await aiRead('/ai/projects/' + pid + '/instructions/' + latest.id);
        if (!active || epoch !== ai.epoch || ai.projectID !== pid) return;
        ai.clipID = value.clip_id; choice.value = latest.id; aiFill(value);
        aiNotice(value.target_origin === 'manual' ? '已恢复手工意图记录。' : '已恢复审阅记录；来源以服务端记录为准。');
      } else { aiFill(null); aiNotice('暂无已保存意图。'); }
    } catch (error) { if (active && ai.projectID === pid && error.name !== 'AbortError') aiNotice(message(error)); }
    finally { if (reading === ai.instructionRead) { ai.loading = false; aiRender(); } }
  }
  async function aiLoadInstruction(id) {
    if (!id || !project || aiUnsaved()) return;
    var pid = project.project_id, epoch = ++ai.epoch, reading = ++ai.instructionRead;
    ai.loading = true; aiRender();
    try {
      var value = await aiRead('/ai/projects/' + pid + '/instructions/' + id);
      if (active && epoch === ai.epoch && ai.projectID === pid) { ai.clipID = value.clip_id; aiFill(value); aiNotice('已读取意图记录。'); }
    } catch (error) { if (active && ai.projectID === pid && error.name !== 'AbortError') aiNotice(message(error)); }
    finally { if (reading === ai.instructionRead) { ai.loading = false; aiRender(); } }
  }
  async function aiSave() {
    var clip = aiClip();
    if (!cleanExportProject() || !clip || ai.busy || ai.loading) return;
    var pid = project.project_id, revision = project.revision, epoch = ++ai.epoch, old = ai.instruction;
    var fields = { instruction_id: old && old.clip_id === clip.clip_id ? old.instruction_id : null,
      clip_id: clip.clip_id, preset_id: byId('wbAIPreset').value,
      user_instruction: byId('wbAIInstruction').value.trim(), target_description: byId('wbAITarget').value.trim(),
      changes: aiRows('changes'), preserve: aiRows('preserve'), unresolved: [] };
    if (!fields.user_instruction) { aiNotice('请输入编辑指令。'); return; }
    if (!fields.target_description) fields.unresolved.push('target_description_required');
    ai.busy = true; aiRender();
    try {
      var value = await json('/ai/projects/' + pid + '/instructions', { method: 'POST',
        json: { expected_head_revision: fields.instruction_id ? old.revision : 0, fields: fields } });
      if (!active || epoch !== ai.epoch || ai.projectID !== pid || project.revision !== revision) return;
      aiFill(value); aiNotice('手工意图已保存，未进行 AI 理解或模型调用。');
      var choice = byId('wbAIHistory');
      if (!Array.from(choice.options).some(function (option) { return option.value === value.instruction_id; }))
        choice.add(new Option('意图 · v' + value.revision, value.instruction_id));
      choice.value = value.instruction_id;
    } catch (error) { aiNotice(message(error) + ' 意图草稿仍保留；不自动重发。'); }
    finally { ai.busy = false; aiRender(); }
  }
  async function aiDiscover() {
    try {
      var results = await Promise.all([aiRead('/ai/profiles'), aiRead('/ai/capability-catalog')]);
      if (!active) return;
      var value = results[0], catalog = results[1];
      ai.profiles = value.profiles; ai.mode = value.execution_mode;
      ai.catalog = catalog.capabilities || [];
      ai.catalogRouting = catalog.result_routing || null;
      var select = byId('wbAIProfile'), previous = select.value;
      select.replaceChildren(new Option(
        ai.profiles.length || ai.catalog.length ? '选择模型与能力' : 'AI 理解/编辑不可用', ''));
      ai.profiles.forEach(function (profile) {
        select.add(new Option((profile.operation === 'video_understand' ? '理解' : '编辑') + ' · ' + profile.model_id +
          (profile.evidence_level === 'fixture' ? ' · 隔离模拟' : ' · 受控分析'), profile.profile_id));
      });
      ai.catalog.forEach(function (entry) {
        var label = (entry.capability === 'understanding' ? '理解' :
          entry.capability === 'generation' ? '生成' : '编辑') + ' · ' +
          entry.provider_id + '/' + entry.model_id + ' · ' + entry.availability;
        select.add(new Option(label, 'catalog:' + entry.profile_id));
      });
      select.value = ai.profiles.some(function (item) { return item.profile_id === previous; }) ||
        ai.catalog.some(function (item) { return 'catalog:' + item.profile_id === previous; }) ? previous : '';
      aiParameters(false); aiRender();
    } catch (_) { ai.profiles = []; ai.catalog = []; ai.catalogRouting = null; ai.mode = 'unavailable'; aiRender(); }
  }
  function aiProfile() { return ai.profiles.find(function (item) { return item.profile_id === byId('wbAIProfile').value; }); }
  function aiCatalogEntry() {
    var value = byId('wbAIProfile').value || '';
    if (!value.startsWith('catalog:')) return null;
    var id = value.slice('catalog:'.length);
    return ai.catalog.find(function (item) { return item.profile_id === id; }) || null;
  }
  function aiSelectionChoice() {
    var profile = aiProfile(), entry = aiCatalogEntry();
    return profile ? { kind: 'profile', profile: profile } : entry ? { kind: 'catalog', entry: entry } : null;
  }
  function aiCapabilityLabel(capability) {
    return capability === 'understanding' ? '理解' : capability === 'generation' ? '生成' : '编辑';
  }
  function aiResultLane(capability) {
    var lanes = ai.catalogRouting && ai.catalogRouting.lanes;
    if (lanes && lanes[capability]) return lanes[capability];
    return capability === 'understanding' ? 'private_understanding_suggestion' :
      capability === 'generation' ? 'private_candidate' : 'blocked_unverified';
  }
  function aiResultLaneLabel(lane) {
    return lane === 'private_understanding_suggestion' ? '私有理解建议区' :
      lane === 'private_candidate' ? '私有候选区' : '阻断 · 未验证';
  }
  function aiResultLaneText(capability) {
    var lane = aiResultLane(capability);
    return aiResultLaneLabel(lane) + '（' + lane + '）';
  }
  function aiRenderCapabilitySummary(choice) {
    var host = byId('wbAICapabilitySummary');
    if (!host) return;
    host.replaceChildren();
    if (!choice) {
      host.textContent = '选择一个模型后，这里会显示它自己的能力、输入边界和证据状态。';
      return;
    }
    var item = choice.kind === 'catalog' ? choice.entry : choice.profile;
    if (choice.kind !== 'catalog') {
      host.textContent = item.provider_id + '/' + item.model_id + ' · ' +
        (item.operation === 'video_understand' ? '理解' : '编辑') + ' · 已注入执行档案';
      return;
    }
    host.textContent = item.provider_id + '/' + item.model_id + ' · ' +
      aiCapabilityLabel(item.capability) + ' · ' + item.availability +
      ' · 仅离线目录预检 · 结果去向：' + aiResultLaneText(item.capability);
  }
  function aiParameters(invalidate) {
    if (invalidate !== false) aiInvalidate();
    var container = byId('wbAIParameters'), profile = aiProfile(); container.replaceChildren();
    var rules = profile ? profile.parameters : [], advanced = byId('wbAIAdvanced');
    rules.forEach(function (rule) {
      var label = element('label', '', rule.label), input;
      if (rule.allowed_values || rule.value_type === 'boolean') {
        input = element('select'); input.add(new Option('未指定', ''));
        (rule.allowed_values || [true, false]).forEach(function (value) { input.add(new Option(String(value), String(value))); });
      } else {
        input = element('input'); input.type = ['integer', 'number'].includes(rule.value_type) ? 'number' : 'text';
        if (rule.minimum !== null) input.min = rule.minimum;
        if (rule.maximum !== null) input.max = rule.maximum;
        if (rule.step !== null) input.step = rule.step;
      }
      input.dataset.key = rule.key; input.dataset.type = rule.value_type;
      input.value = rule.default_mode === 'value' ? String(rule.default_value) : '';
      input.disabled = !rule.editable; input.required = rule.required;
      input.addEventListener('input', function () { aiInvalidate(); aiRender(); });
      label.append(input); container.append(label);
    });
    advanced.hidden = !rules.length;
    if (rules.length && !advanced.dataset.touched) advanced.open = true;
  }
  function aiParameterValues() {
    var values = {};
    byId('wbAIParameters').querySelectorAll('[data-key]').forEach(function (input) {
      if (input.value === '') return;
      values[input.dataset.key] = input.dataset.type === 'boolean' ? input.value === 'true' :
        ['number', 'integer'].includes(input.dataset.type) ? Number(input.value) : input.value;
    });
    return values;
  }
  function aiSelection() {
    var clip = aiClip();
    return { project_id: project.project_id, expected_project_revision: project.revision, clip_id: clip.clip_id,
      source: { asset_id: clip.asset_id, source_in_us: clip.source_in_us, source_out_us: clip.source_out_us }, references: [] };
  }
  function aiSignature() {
    return JSON.stringify([ai.context, ai.clipID, ai.instruction, ai.dirty, byId('wbAIProfile').value, aiParameterValues()]);
  }
  function aiPlanCurrent(plan, signature) {
    return active && cleanExportProject() && !ai.dirty && ai.plan === plan &&
      aiSignature() === signature && Date.parse(plan.expires_at) > Date.now();
  }
  function aiDetail(host, label, value) {
    var names = { target: '对象', property: '属性', instruction: '要求', mime_type: '格式',
      video_codec: '编码', pixel_format: '像素格式', container: '容器', width: '宽', height: '高',
      fps_num: '帧率分子', fps_den: '帧率分母', expected_duration_us: '预计时长（微秒）',
      duration_us: '时长（微秒）', audio_policy: '音频策略', audio_mode: '音频行为', has_audio: '含音轨',
      byte_length: '字节数', role: '用途', kinds: '媒体类型', mime_types: '格式', min_count: '最少数量',
      max_count: '最多数量', max_bytes_each: '单项字节上限', min_duration_us: '最短时长（微秒）',
      max_duration_us: '最长时长（微秒）', max_width: '最大宽度', max_height: '最大高度' };
    function format(item) {
      if (item === null || item === undefined) return '未指定';
      if (typeof item === 'boolean') return item ? '是' : '否';
      if (Array.isArray(item)) return item.length ? item.map(format).join('\n') : '无';
      if (typeof item === 'object') return Object.keys(item).map(function (key) { return (names[key] || key) + '：' + format(item[key]); }).join(' · ');
      var property = AI_PROPERTIES.find(function (pair) { return pair[0] === item; });
      return property ? property[1] : String(item);
    }
    host.append(element('dt', '', label), element('dd', '', format(value)));
  }
  function aiShowCatalogPreflight(result, signature) {
    var host = byId('wbAIReview'); host.replaceChildren();
    var detail = element('dl', 'wb-ai-review');
    var profile = result.profile;
    aiDetail(detail, '预检类型', '模型无关能力目录 · 离线预检');
    aiDetail(detail, '模型', result.provider_id + '/' + result.model_id);
    aiDetail(detail, '能力', profile ? aiCapabilityLabel(profile.capability) : result.capability);
    aiDetail(detail, '状态', result.allowed ? '证据满足' : '阻断 · ' + result.reason);
    aiDetail(detail, '可用性', profile ? profile.availability + ' · ' + profile.readiness : result.availability);
    if (profile) {
      aiDetail(detail, '输入模式', profile.input_modes);
      aiDetail(detail, '响应路径', profile.response_text_path);
      aiDetail(detail, '输入边界', profile.local_input_boundary);
      aiDetail(detail, '留存/价格', { retention: profile.retention, pricing: profile.pricing });
      aiDetail(detail, '合成协议', profile.synthetic_only ? '仅离线合成，不访问网络' : '未声明');
      aiDetail(detail, '结果去向', '仅 private_candidate；不修改原工程');
    }
    var lane = result.result_lane || (profile ? aiResultLane(profile.capability) : null);
    if (lane) aiDetail(detail, '结果路由', aiResultLaneLabel(lane) + '（' + lane + '）');
    if (result.reuse_api) aiDetail(detail, '复用接口', result.reuse_api + ' · 需人工明确审阅');
    if (result.decision_id) aiDetail(detail, '冻结决定', result.decision_id.slice(0, 18) + '…');
    aiDetail(detail, '自动行为', '不重试 · 不回退 · 不切换模型 · 不隐式抽帧/转码');
    host.append(detail);
    if (result.allowed) {
      var note = element('p', 'wb-ai-preflight-state',
        '目录证据满足；仍需现有受控执行档案才能提交，当前不会自动创建任务。');
      host.append(note);
    } else {
      var blocked = element('p', 'wb-ai-preflight-state',
        '当前模型不能进入执行或候选流程；请补齐该 provider/model/capability 的独立证据。');
      host.append(blocked);
    }
    ai.catalogPreflight = { result: result, signature: signature, decision: result.decision || null };
  }
  async function aiPreflight() {
    if (byId('wbAIPreflight').disabled) return;
    var choice = aiSelectionChoice(), profile = choice && choice.kind === 'profile' ? choice.profile : null;
    var signature = aiSignature(), epoch = ++ai.epoch;
    if (choice && choice.kind === 'catalog') {
      ai.busy = true; aiRender();
      try {
        var catalogResult = await json('/ai/capability-preflight', { method: 'POST', json: {
          provider_id: choice.entry.provider_id, model_id: choice.entry.model_id,
          capability: choice.entry.capability,
        } });
        if (!active || epoch !== ai.epoch || signature !== aiSignature()) return;
        aiShowCatalogPreflight(catalogResult, signature);
        aiNotice('目录预检完成；未创建任务、未发送请求。');
      } catch (error) { aiNotice(message(error)); }
      finally { ai.busy = false; aiRender(); }
      return;
    }
    if (!profile) return;
    var operation = profile.operation === 'video_understand' ? 'analysis' : 'edit';
    var payload = { instruction_ref: { instruction_id: ai.instruction.instruction_id, revision: ai.instruction.revision },
      profile_id: profile.profile_id, parameter_values: aiParameterValues(), selection: aiSelection() };
    if (operation === 'edit') payload.audio_policy = 'silent';
    ai.busy = true; aiRender();
    try {
      var plan = await json('/ai/' + operation + '-plans', { method: 'POST', json: payload });
      if (!active || epoch !== ai.epoch || signature !== aiSignature()) return;
      ai.plan = plan; ai.stalePlan = false; aiShowPlan(plan, signature); aiNotice('预检完成，尚未确认或提交。');
    } catch (error) { aiNotice(message(error)); }
    finally { ai.busy = false; aiRender(); }
  }
  function aiShowPlan(plan, signature) {
    var host = byId('wbAIReview'); host.replaceChildren();
    var detail = element('dl', 'wb-ai-review');
    aiDetail(detail, '执行环境', plan.disclosure.execution_mode === 'offline_fixture' ?
      '隔离模拟测试，非真实 AI' : '受控分析，真实调用需单独授权');
    aiDetail(detail, '指令', plan.instruction.user_instruction);
    aiDetail(detail, '目标描述', plan.instruction.target_description);
    aiDetail(detail, '来源', plan.instruction.target_origin === 'manual' ? '手工填写' : '已审阅分析结果');
    aiDetail(detail, '修改清单', plan.instruction.changes);
    aiDetail(detail, '保留清单', plan.instruction.preserve);
    aiDetail(detail, '未解决项', plan.instruction.unresolved);
    aiDetail(detail, '源区间', seconds(plan.selection.source.source_in_us) + '–' + seconds(plan.selection.source.source_out_us) + ' 秒');
    aiDetail(detail, '模型', plan.profile.model_id);
    aiDetail(detail, '输入边界', plan.profile.input_rules);
    aiDetail(detail, '参数', plan.parameter_values);
    aiDetail(detail, '服务端省略参数', plan.provider_omissions);
    aiDetail(detail, '预计输出', plan.expected_output);
    aiDetail(detail, '音频策略', plan.audio_policy || '分析无输出音轨');
    aiDetail(detail, '素材传输', plan.disclosure.media_delivery);
    aiDetail(detail, '源音轨可能上传', plan.disclosure.source_audio_may_be_uploaded ? '是；静音输出不代表源音轨剥离' : '否');
    aiDetail(detail, '留存', plan.disclosure.retention + ' · ' + plan.disclosure.retention_summary);
    aiDetail(detail, '清理', plan.disclosure.cleanup);
    aiDetail(detail, '费用', plan.disclosure.pricing + ' · ' + plan.disclosure.pricing_summary);
    aiDetail(detail, '有效期', plan.expires_at);
    var label = element('label', 'wb-ai-consent'), check = element('input'); check.type = 'checkbox'; check.id = 'wbAIConsentCheck';
    label.append(check, document.createTextNode('已审阅目标、输入、输出、留存与费用披露，授权本次 ' + plan.authorized_actions.join(' / ')));
    var confirm = button('确认并提交本次模拟任务', function () { aiConfirm(plan, signature); }, 'wb-primary');
    confirm.id = 'wbAIConfirm'; confirm.disabled = true;
    check.onchange = function () { confirm.disabled = !check.checked || !aiPlanCurrent(plan, signature); };
    host.append(detail, label, confirm);
  }
  async function aiConfirm(plan, signature) {
    if (ai.busy || !byId('wbAIConsentCheck').checked || !aiPlanCurrent(plan, signature)) return;
    ai.busy = true; byId('wbAIConfirm').disabled = true; aiRender();
    try {
      var consent = await json('/ai/consents', { method: 'POST', json: {
        plan_ref: plan.plan_ref, authorized_actions: plan.authorized_actions } });
      // Grant and submit are distinct boundaries; intervening edits revoke this UI attempt.
      if (!aiPlanCurrent(plan, signature)) { aiNotice('上下文已变化，本次确认未提交。'); return; }
      var task = await json('/ai/submissions', { method: 'POST', json: { consent_id: consent.consent_id } });
      if (active && project && task.project_id === project.project_id) {
        ai.tasks = [task].concat(ai.tasks.filter(function (item) { return item.task_id !== task.task_id; }));
        aiNotice('模拟任务已受理。结果不会自动采纳。'); aiRenderTasks(); aiScheduleTasks();
      }
    } catch (error) {
      aiNotice(message(error) + ' 结果需对账；不会自动重发。');
    } finally { ai.stalePlan = false; aiInvalidate(false); ai.busy = false; aiRender(); }
  }
  function aiScheduleTasks() {
    clearTimeout(ai.taskTimer);
    if (active && ai.tasks.some(function (task) { return !AI_TERMINAL.has(task.state); }))
      ai.taskTimer = setTimeout(aiRefreshTasks, 1500);
  }
  async function aiRefreshTasks() {
    if (!active || !project) return;
    var pid = project.project_id, read = ++ai.taskRead;
    clearTimeout(ai.taskTimer);
    try {
      var entries = await aiHistory('tasks'), tasks = [];
      for (var entry of entries) {
        if (!active || read !== ai.taskRead || ai.projectID !== pid) return;
        tasks.push(await aiRead('/ai/tasks/' + entry.id));
      }
      if (!active || read !== ai.taskRead || ai.projectID !== pid) return;
      ai.tasks = tasks.reverse(); aiRenderTasks(); aiScheduleTasks();
      if (!tasks.length) aiNotice('没有任务记录；不会重新提交旧确认。');
    } catch (error) { if (active && ai.projectID === pid && error.name !== 'AbortError') aiNotice(message(error) + ' 已停止自动查询，请手动对账。'); }
  }
  function aiRenderTasks() {
    var host = byId('wbAITasks'); if (!host) return;
    aiSyncCandidates();
    host.replaceChildren();
    ai.tasks.forEach(function (task) {
      var row = element('div', 'wb-ai-task'); row.dataset.taskId = task.task_id;
      row.append(element('strong', '', (task.operation === 'analysis' ? '理解' : '编辑') + ' · ' + (AI_STATES[task.state] || task.state)));
      if (task.reason_code) row.append(element('span', '', task.reason_code));
      if (!AI_TERMINAL.has(task.state)) {
        var cancel = button('取消任务', async function () {
          cancel.disabled = true;
          try { await json('/ai/tasks/' + task.task_id + '/cancel', { method: 'POST', json: {} }); await aiRefreshTasks(); }
          catch (error) { aiNotice(message(error) + ' 请对账，不会重发。'); }
        });
        cancel.disabled = task.cancel_requested; row.append(cancel);
      }
      if (task.result && task.result.kind === 'analysis') row.append(button(
        ai.mode === 'offline_fixture' ? '审阅模拟分析' : '审阅分析建议', function () { aiReviewAnalysis(task); }));
      if (task.result && task.result.kind === 'candidate') row.append(button('比较私有候选', function () { aiCompare(task.result.candidate_id); }));
      host.append(row);
    });
    renderE1Guide();
  }
  function aiSyncCandidates() {
    var seen = new Set(), candidates = [];
    ai.tasks.forEach(function (task) {
      var result = task.result;
      if (!result || result.kind !== 'candidate' || !result.candidate_id || seen.has(result.candidate_id)) return;
      seen.add(result.candidate_id); candidates.push(result.candidate_id);
    });
    ai.candidates = candidates;
    if (!ai.candidateID) { ai.candidateIndex = -1; return; }
    ai.candidateIndex = candidates.indexOf(ai.candidateID);
    if (ai.candidateIndex < 0) aiClearComparison();
  }
  async function aiReviewAnalysis(task) {
    if (ai.busy || ai.dirty || !cleanExportProject()) { aiNotice('请先保存工程与手工意图。'); return; }
    var epoch = ++ai.epoch, pid = ai.projectID;
    try {
      var result = await aiRead('/ai/analyses/' + task.result.analysis_id + '/result');
      var bound = await aiRead('/ai/plans/analysis/' + result.plan_ref.plan_id);
      if (!active || epoch !== ai.epoch || pid !== ai.projectID) return;
      var host = byId('wbAIReview'); host.replaceChildren();
      var detail = element('dl', 'wb-ai-review');
      var simulated = bound.disclosure.execution_mode === 'offline_fixture';
      aiDetail(detail, '来源', simulated ? '隔离模拟分析，非真实 AI' : '受控分析结果，须人工核对');
      ['target_description', 'changes', 'preserve', 'ambiguity', 'unresolved'].forEach(function (key) { aiDetail(detail, key, result[key]); });
      var accept = button(simulated ? '明确接受此模拟目标' : '明确接受此分析目标', async function () {
        if (ai.busy || epoch !== ai.epoch || ai.dirty || !cleanExportProject()) return;
        ai.busy = true; accept.disabled = true; aiRender();
        try {
          var value = await json('/ai/analyses/' + result.analysis_id + '/accept', { method: 'POST',
            json: { expected_instruction_revision: result.input_instruction_revision } });
          if (active && epoch === ai.epoch && pid === ai.projectID) { ai.clipID = value.clip_id; aiFill(value); aiNotice(
            (simulated ? '模拟目标' : '分析目标') + '已明确接受，编辑仍需独立预检与确认。'); }
        } catch (error) { aiNotice(message(error)); }
        finally { ai.busy = false; aiRender(); }
      });
      accept.id = 'wbAIAcceptAnalysis';
      accept.disabled = !ai.instruction || bound.instruction.instruction_id !== ai.instruction.instruction_id ||
        ai.instruction.revision !== result.input_instruction_revision || result.unresolved.length > 0 || !['none', 'low'].includes(result.ambiguity);
      host.append(detail, accept);
    } catch (error) { aiNotice(message(error)); }
  }
  function aiClearComparison(clearSelection) {
    ai.compareEpoch++;
    if (ai.compareAbort) ai.compareAbort.abort();
    ai.compareAbort = null;
    ai.compareURLs.forEach(function (url) { URL.revokeObjectURL(url); }); ai.compareURLs = [];
    if (byId('wbAIComparison')) byId('wbAIComparison').replaceChildren();
    if (clearSelection !== false) { ai.candidateID = ''; ai.candidateIndex = -1; ai.compareMode = 'both'; }
  }
  async function aiCandidatePlan(candidate, signal) {
    var entries = await aiHistory('consents', signal);
    for (var entry of entries) {
      var consent = await json('/ai/consents/' + entry.id, { signal: signal });
      if (consent.task_id === candidate.task_id)
        return json('/ai/plans/' + consent.plan_ref.operation + '/' + consent.plan_ref.plan_id, { signal: signal });
    }
    throw failure('not_found');
  }
  async function aiCompare(id) {
    if (!project || ai.busy) return;
    var candidateIndex = ai.candidates.indexOf(id);
    if (candidateIndex < 0) return;
    aiClearComparison(false);
    ai.candidateID = id; ai.candidateIndex = candidateIndex;
    applyWorkspace('d2', false);
    var epoch = ai.compareEpoch, pid = project.project_id, controller = new AbortController();
    ai.compareAbort = controller;
    var host = byId('wbAIComparison');
    function current() { return active && epoch === ai.compareEpoch && pid === ai.projectID; }
    host.append(element('p', '', '正在读取私有候选…'));
    try {
      var candidate = await json('/ai/candidates/' + id, { signal: controller.signal });
      if (!current()) return;
      if (candidate.source_project_id !== pid) throw failure('conflict');
      host.replaceChildren();
      var heading = element('div', 'wb-section-heading wb-ai-candidate-heading');
      var close = button('×', aiClearComparison, 'wb-icon-button'); close.title = '关闭比较'; close.setAttribute('aria-label', '关闭比较');
      var navigation = element('div', 'wb-ai-candidate-navigation');
      var previous = button('‹', function () { aiCompare(ai.candidates[ai.candidateIndex - 1]); }, 'wb-icon-button');
      previous.id = 'wbAICandidatePrevious'; previous.title = '上一个候选'; previous.setAttribute('aria-label', '上一个候选');
      previous.disabled = ai.candidateIndex <= 0;
      var position = element('span', 'wb-ai-candidate-position', '候选 ' + (ai.candidateIndex + 1) + ' / ' + ai.candidates.length);
      position.id = 'wbAICandidatePosition'; position.setAttribute('aria-live', 'polite');
      var next = button('›', function () { aiCompare(ai.candidates[ai.candidateIndex + 1]); }, 'wb-icon-button');
      next.id = 'wbAICandidateNext'; next.title = '下一个候选'; next.setAttribute('aria-label', '下一个候选');
      next.disabled = ai.candidateIndex < 0 || ai.candidateIndex >= ai.candidates.length - 1;
      navigation.append(previous, position, next);
      heading.append(element('h2', '', '原片 / 私有候选'), navigation, close); host.append(heading);
      var status = element('p', 'wb-ai-candidate-state', {
        private: '私有候选 · 尚未接受', mismatch: '输出不符合接收规则 · 不可接受',
        accepted: '已接受为新工程', discarded: '已放弃 · 文件保留在私有存储',
      }[candidate.disposition] || '不可用');
      host.append(status);
      var facts = element('dl', 'wb-ai-review');
      aiDetail(facts, '实际输出', candidate.actual); aiDetail(facts, '预期输出', candidate.expected);
      aiDetail(facts, '接收检查', candidate.mismatch_codes); host.append(facts);
      var eligibility = aiCandidateEligibility(candidate);
      var eligibilityNode = element('p', 'wb-ai-candidate-eligibility', eligibility.text);
      eligibilityNode.id = 'wbAICandidateEligibility'; eligibilityNode.dataset.state = eligibility.allowed ? 'eligible' : 'blocked';
      host.append(eligibilityNode);
      var actions = element('div', 'wb-ai-actions'); host.append(actions);
      if (candidate.destination_project_id) {
        actions.append(button('打开新工程', function () { loadProject(candidate.destination_project_id); }));
        return;
      }
      if (!candidate.preview_available) return;
      var accept = button('接受为新工程', function () { settle('accept'); }, 'wb-primary');
      var discard = button('放弃候选', function () { settle('discard'); });
      accept.id = 'wbAIAcceptCandidate'; discard.id = 'wbAIDiscardCandidate';
      accept.disabled = !eligibility.allowed;
      discard.disabled = ai.busy;
      var reconcile = button('对账候选状态', function () { aiCompare(id); }); reconcile.id = 'wbAICandidateRefresh';
      actions.append(accept, discard, reconcile);
      async function settle(action) {
        if (!current() || ai.busy || (action === 'accept' && !aiCandidateEligibility(candidate).allowed)) return;
        if (!window.confirm(action === 'accept' ? '将此候选接受为新工程？原工程保持不变。' : '放弃此候选？不会物理删除私有文件。')) return;
        ai.busy = true; accept.disabled = true; discard.disabled = true; reconcile.disabled = true; aiRender();
        var payload = { expected_candidate_revision: candidate.revision }, settledHere = false;
        if (action === 'accept') payload.expected_project_revision = candidate.source_project_revision;
        try {
          await json('/ai/candidates/' + id + '/' + action, { method: 'POST', json: payload });
          if (current()) {
            aiClearComparison(false); settledHere = true;
            aiNotice(action === 'accept' ? '候选已接受为新工程，原工程未修改。' : '候选已放弃，未物理删除文件。');
          }
        } catch (error) {
          if (current()) { status.textContent = message(error) + ' 操作结果待对账，不会自动重发。'; reconcile.disabled = false; }
        } finally {
          ai.busy = false; aiRender();
          if (settledHere && active && pid === ai.projectID) await aiCompare(id);
        }
      }
      var plan = await aiCandidatePlan(candidate, controller.signal);
      if (!current()) return;
      var viewControls = element('div', 'wb-ai-compare-modes');
      viewControls.setAttribute('role', 'toolbar'); viewControls.setAttribute('aria-label', '候选比较视图');
      var grid = element('div', 'wb-ai-compare-grid');
      function setCompareMode(mode) {
        if (!['source', 'candidate', 'both'].includes(mode)) mode = 'both';
        ai.compareMode = mode; grid.dataset.view = mode;
        viewControls.querySelectorAll('button[data-candidate-view]').forEach(function (node) {
          node.setAttribute('aria-pressed', String(node.dataset.candidateView === mode));
        });
      }
      [['source', '原片'], ['candidate', '候选'], ['both', '并排']].forEach(function (item) {
        var control = button(item[1], function () { setCompareMode(item[0]); });
        control.dataset.candidateView = item[0]; viewControls.append(control);
      });
      host.append(viewControls, grid); setCompareMode(ai.compareMode);
      var sourcePanel = element('div', 'wb-ai-compare-source'), resultPanel = element('div', 'wb-ai-compare-candidate');
      sourcePanel.append(element('h3', '', '原片 · 选定区间'));
      resultPanel.append(element('h3', '', '私有候选 · 隔离模拟，非真实 AI'));
      grid.append(sourcePanel, resultPanel);
      async function preview(panel, path, bytes, interval) {
        if (bytes > MAX_PREVIEW) { panel.append(element('p', '', '超过 64 MiB 浏览器预览上限，预览不可用；不代表媒体无效。')); return; }
        try {
          var response = await request(path, { signal: controller.signal });
          var blob = await boundedBlob(response, MAX_PREVIEW);
          if (!current()) return;
          var url = URL.createObjectURL(blob); ai.compareURLs.push(url);
          var video = element('video'); video.controls = true; video.preload = 'metadata'; video.playsInline = true; video.src = url;
          if (interval) {
            video.addEventListener('loadedmetadata', function () { video.currentTime = interval.source_in_us / 1000000; });
            video.addEventListener('timeupdate', function () {
              if (video.currentTime >= interval.source_out_us / 1000000) video.pause();
            });
            video.addEventListener('play', function () {
              if (video.currentTime < interval.source_in_us / 1000000 || video.currentTime >= interval.source_out_us / 1000000)
                video.currentTime = interval.source_in_us / 1000000;
            });
          }
          panel.append(video);
        } catch (error) { if (current() && error.name !== 'AbortError') panel.append(element('p', '', message(error))); }
      }
      var asset = await json('/assets/' + plan.selection.source.asset_id, { signal: controller.signal });
      if (!current()) return;
      await preview(sourcePanel, '/assets/' + asset.asset_id + '/content', asset.byte_length, plan.selection.source);
      if (!current()) return;
      await preview(resultPanel, '/ai/candidates/' + id + '/content', candidate.actual.byte_length, null);
    } catch (error) {
      if (current() && error.name !== 'AbortError') host.append(element('p', '', message(error)));
    }
  }
  function aiCandidateEligibility(candidate) {
    if (candidate.disposition === 'accepted') return { allowed: false, text: '不可接收：此候选已经接受为新工程。' };
    if (candidate.disposition === 'discarded') return { allowed: false, text: '不可接收：此候选已经放弃，私有文件未被物理删除。' };
    if (candidate.disposition === 'mismatch') return { allowed: false, text: '不可接收：输出与已确认的时长、画布或静音规则不一致。' };
    if (candidate.disposition !== 'private' || !candidate.preview_available) return { allowed: false, text: '不可接收：候选当前不可用或无法验证私有预览。' };
    if (!cleanExportProject()) return { allowed: false, text: '不可接收：工程有未保存修改、保存中状态或版本冲突。' };
    if (ai.dirty) return { allowed: false, text: '不可接收：手工意图有未保存修改。' };
    if (project.revision !== candidate.source_project_revision)
      return { allowed: false, text: '不可接收：工程版本已变化，此候选绑定的是旧版本。' };
    return { allowed: true, text: '可以接收：候选仍为私有状态，工程与意图版本一致。接受后将创建新工程，原工程保持不变。' };
  }
  function aiMount() {
    var host = element('section', 'wb-ai'); host.setAttribute('aria-label', '提示词编辑');
    host.innerHTML = `
      <div class="wb-ai-heading"><div><span class="wb-tier-badge">核心</span><h2>AI 视频编辑</h2></div><span id="wbAIAvailability" role="status">AI 理解/编辑不可用</span></div>
      <nav class="wb-ai-path" aria-label="AI 视频编辑流程"><span>片段</span><span>意图</span><span>预检</span><span>候选</span></nav>
      <section id="wbE1Guide" class="wb-e1-guide" aria-labelledby="wbE1GuideTitle" hidden>
        <div class="wb-e1-guide-copy"><span id="wbE1GuideEyebrow" class="wb-e1-guide-eyebrow">准备素材</span><h3 id="wbE1GuideTitle">保存工程后再开始</h3><p id="wbE1GuideText"></p></div>
        <button type="button" id="wbE1GuideAction" class="wb-button">查看下一步</button>
      </section>
      <section class="wb-ai-stage wb-ai-source-stage" aria-labelledby="wbAISourceStageTitle">
        <div class="wb-stage-heading"><span>1</span><h3 id="wbAISourceStageTitle">选择片段</h3></div>
        <div class="wb-ai-source"><label>视频片段<select id="wbAIClip"></select></label>
          <button type="button" id="wbAIPrepare" class="wb-button">使用所选视频</button>
          <button type="button" id="wbAIRange" class="wb-button">调整源区间</button>
          <span id="wbAISource" class="wb-muted"></span></div>
        <div class="wb-ai-source-actions"><button type="button" id="wbAIImport" class="wb-button">导入视频</button><button type="button" id="wbAILibrary" class="wb-button">从媒体库选择</button><button type="button" id="wbAIShowMedia" class="wb-button">查看素材与预览</button></div>
      </section>
      <section class="wb-ai-stage wb-ai-instruction-stage" aria-labelledby="wbAIInstructionStageTitle">
        <div class="wb-stage-heading"><span>2</span><h3 id="wbAIInstructionStageTitle">描述修改</h3></div>
        <fieldset id="wbAIForm" class="wb-ai-form">
          <div class="wb-ai-preset-group"><span id="wbAIPresetLabel">编辑方式</span><div id="wbAIPresetShelf" class="wb-ai-preset-shelf" role="group" aria-labelledby="wbAIPresetLabel"></div><select id="wbAIPreset" class="wb-sr-only" aria-label="编辑类型" aria-hidden="true" tabindex="-1"></select></div>
          <label class="wb-ai-prompt-field"><span>自由提示词</span><textarea id="wbAIInstruction" maxlength="8000" rows="5" placeholder="描述希望画面如何变化"></textarea></label>
          <section class="wb-ai-intent-review" aria-labelledby="wbAIIntentReviewTitle">
            <div class="wb-section-heading"><h2 id="wbAIIntentReviewTitle">目标与边界</h2><span id="wbAIOrigin">手工填写</span></div>
            <label class="wb-ai-target-field"><span>目标描述</span><textarea id="wbAITarget" maxlength="8000" rows="3"></textarea></label>
            <div class="wb-ai-lists"><div><div class="wb-section-heading"><h2>修改清单</h2><button type="button" id="wbAIAddChange" class="wb-icon-button" title="添加修改项" aria-label="添加修改项">+</button></div><div id="wbAIChanges"></div></div>
              <div><div class="wb-section-heading"><h2>保留清单</h2><button type="button" id="wbAIAddPreserve" class="wb-icon-button" title="添加保留项" aria-label="添加保留项">+</button></div><div id="wbAIPreserve"></div></div></div>
          </section>
        </fieldset>
        <div class="wb-ai-intent-actions"><button type="button" id="wbAISave" class="wb-button wb-primary">保存手工意图</button>
          <details class="wb-ai-history-tools"><summary>历史与恢复</summary><div><select id="wbAIHistory" aria-label="已保存意图"><option value="">已保存意图</option></select><button type="button" id="wbAIRestore" class="wb-button">恢复最新记录</button></div></details></div>
      </section>
      <section class="wb-ai-stage wb-ai-run-stage" aria-labelledby="wbAIRunStageTitle">
        <div class="wb-stage-heading"><span>3</span><h3 id="wbAIRunStageTitle">预检与确认</h3></div>
        <div class="wb-ai-actions wb-ai-preflight-controls"><label>模型与能力<select id="wbAIProfile"><option value="">AI 理解/编辑不可用</option></select></label><button type="button" id="wbAIPreflight" class="wb-button wb-primary" disabled>能力预检</button></div>
        <div id="wbAICapabilitySummary" class="wb-ai-capability-summary" role="status">选择一个模型后，这里会显示它自己的能力、输入边界和证据状态。</div>
        <details id="wbAIAdvanced" class="wb-ai-advanced" hidden><summary>高级参数</summary><fieldset id="wbAIParameters" class="wb-ai-parameters"></fieldset></details>
        <p id="wbAIDraftState" class="wb-ai-preflight-state" data-state="blocked" role="status"></p><p id="wbAINotice" role="status"></p><div id="wbAIReview"></div>
      </section>
      <section class="wb-ai-stage wb-ai-result-stage" aria-labelledby="wbAIResultStageTitle">
        <div class="wb-stage-heading"><span>4</span><h3 id="wbAIResultStageTitle">任务与候选</h3><button type="button" id="wbAIRefreshTasks" class="wb-button">对账任务记录</button></div>
        <div id="wbAITasks"></div><div id="wbAIComparison"></div>
      </section>`;
    root.querySelector('#wbMediaWorkspace').before(host);
    AI_PRESETS.forEach(function (item) { byId('wbAIPreset').add(new Option(item[1], item[0])); });
    AI_PRESETS.forEach(function (item) {
      var preset = button(item[1], function () {
        if (byId('wbAIPreset').value === item[0]) return;
        byId('wbAIPreset').value = item[0]; aiSyncPresetShelf(); aiEdited();
      }, 'wb-ai-preset');
      preset.dataset.aiPreset = item[0]; preset.setAttribute('aria-pressed', 'false');
      byId('wbAIPresetShelf').append(preset);
    });
    byId('wbAIPreset').value = 'free_edit';
    aiSyncPresetShelf();
    byId('wbAIPreset').addEventListener('input', function () { aiSyncPresetShelf(); aiEdited(); });
    ['wbAIInstruction', 'wbAITarget'].forEach(function (id) { byId(id).addEventListener('input', aiEdited); });
    byId('wbAIAddChange').onclick = function () { if (byId('wbAIChanges').children.length < 16) { aiRow('changes'); aiEdited(); } };
    byId('wbAIAddPreserve').onclick = function () { if (byId('wbAIPreserve').children.length < 16) { aiRow('preserve'); aiEdited(); } };
    byId('wbAISave').onclick = aiSave;
    byId('wbAIPreflight').onclick = aiPreflight;
    byId('wbAIProfile').onchange = function () { aiParameters(true); aiRender(); };
    byId('wbAIAdvanced').addEventListener('toggle', function () { this.dataset.touched = 'true'; });
    byId('wbAIRefreshTasks').onclick = aiRefreshTasks;
    byId('wbAIRestore').onclick = function () { aiRestore(true); };
    byId('wbAIHistory').onchange = function () { aiLoadInstruction(this.value); };
    byId('wbAIClip').onchange = function () {
      if (aiUnsaved()) { this.value = ai.clipID; return; }
      ai.clipID = this.value; aiFill(null);
      var clip = aiClip(); if (clip) selectAsset(clip.asset_id, false, clip.clip_id);
    };
    byId('wbAIPrepare').onclick = function () { if (selected && selected.kind === 'video') openClipEditor(null, selected.asset_id); };
    byId('wbAIRange').onclick = function () { if (aiClip()) openClipEditor(ai.clipID); };
    byId('wbAIImport').onclick = function () { byId('wbFileInput').click(); };
    byId('wbAILibrary').onclick = openLibrary;
    byId('wbAIShowMedia').onclick = function () {
      var media = byId('wbMediaWorkspace'); media.open = true; media.scrollIntoView({ block: 'start' });
    };
  }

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
  function readWorkspaceMode() {
    try {
      var value = localStorage.getItem(STORAGE + 'workspace');
      return WORKSPACE_MODES.has(value) ? value : 'a1';
    } catch (_) { return 'a1'; }
  }
  function readWorkbenchTheme() {
    try {
      var value = localStorage.getItem(STORAGE + 'theme');
      return WORKBENCH_THEMES.has(value) ? value : 'mica';
    } catch (_) { return 'mica'; }
  }
  function applyWorkbenchTheme(name, persist) {
    if (!WORKBENCH_THEMES.has(name)) name = 'mica';
    workbenchTheme = name;
    root.dataset.wbTheme = name;
    if (byId('wbTheme')) byId('wbTheme').value = name;
    if (persist !== false) {
      try { localStorage.setItem(STORAGE + 'theme', name); } catch (_) {}
    }
  }
  function readWorkspacePrefs() {
    try {
      var parsed = JSON.parse(localStorage.getItem(STORAGE + 'workspaceSizes') || '{}'), safe = {};
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return safe;
      WORKSPACE_MODES.forEach(function (mode) {
        var value = parsed[mode];
        if (!value || typeof value !== 'object' || Array.isArray(value)) return;
        safe[mode] = {};
        if (Number.isFinite(value.ai)) safe[mode].ai = Math.round(value.ai);
        if (Number.isFinite(value.stage)) safe[mode].stage = Math.round(value.stage);
      });
      return safe;
    } catch (_) { return {}; }
  }
  function workspaceSetting(mode, key) {
    var value = workspacePrefs[mode] && workspacePrefs[mode][key];
    return Number.isFinite(value) ? value : WORKSPACE_DEFAULTS[mode][key];
  }
  function saveWorkspacePrefs() {
    try { localStorage.setItem(STORAGE + 'workspaceSizes', JSON.stringify(workspacePrefs)); }
    catch (_) {}
  }
  function updateSplitterState() {
    if (!root) return;
    var primary = byId('wbLayoutPrimary'), vertical = byId('wbPrimarySplitter'), horizontal = byId('wbStageSplitter');
    if (!primary || !vertical || !horizontal) return;
    var aiWidth = workspaceSetting(workspaceMode, 'ai'), stageHeight = workspaceSetting(workspaceMode, 'stage');
    primary.style.setProperty('--wb-ai-width', aiWidth + 'px');
    primary.style.setProperty('--wb-stage-height', stageHeight + 'px');
    vertical.setAttribute('aria-valuenow', String(aiWidth));
    horizontal.setAttribute('aria-valuenow', String(stageHeight));
  }
  function setWorkspaceSize(key, value, persist) {
    var limits = key === 'ai' ? [300, 560] : [430, Math.max(430, window.innerHeight - 150)];
    value = Math.max(limits[0], Math.min(limits[1], Math.round(value)));
    if (!workspacePrefs[workspaceMode]) workspacePrefs[workspaceMode] = {};
    workspacePrefs[workspaceMode][key] = value;
    updateSplitterState();
    if (persist !== false) saveWorkspacePrefs();
  }
  function resetWorkspaceSizes() {
    delete workspacePrefs[workspaceMode]; saveWorkspacePrefs(); updateSplitterState();
  }
  function setE1Stage(name) {
    if (!['source', 'intent', 'review'].includes(name)) return;
    e1Stage = name; root.dataset.e1Stage = name;
    root.querySelectorAll('[data-e1-stage]').forEach(function (node) {
      if (node.tagName === 'BUTTON') {
        var current = node.dataset.e1Stage === name;
        node.setAttribute('aria-pressed', String(current));
        node.setAttribute('aria-current', current ? 'step' : 'false');
      }
    });
    renderE1Guide();
  }

  function e1Focus(id) {
    var node = byId(id);
    if (!node) return;
    node.scrollIntoView({ block: 'nearest' });
    node.focus({ preventScroll: true });
  }
  function e1TaskButton(match) {
    var host = byId('wbAITasks');
    if (!host) return null;
    return Array.from(host.querySelectorAll('button')).find(function (node) {
      return match.test(node.textContent || '');
    }) || null;
  }
  function e1GuidanceState() {
    var clean = cleanExportProject(), clip = aiClip(), profile = byId('wbAIProfile') && aiProfile();
    var latest = ai.tasks[0], unknown = ai.tasks.find(function (task) {
      return ['upload_unknown', 'submission_unknown'].includes(task.state);
    });
    if (!project || !clean) return {
      eyebrow: '先准备工程', title: '保存工程后再开始',
      text: '当前工程尚未保存。先保存工程，E1 才能绑定素材、意图和后续任务。',
      action: '查看保存按钮', run: function () { e1Focus('wbSave'); }
    };
    if (!clip) return {
      eyebrow: '准备素材', title: '选择一个视频片段',
      text: '从素材与预览中选择视频，或导入本地素材；这里只会准备已有工程状态。',
      action: '查看素材与预览', run: function () { if (byId('wbAIShowMedia')) byId('wbAIShowMedia').click(); }
    };
    if (e1Stage === 'source') return {
      eyebrow: '准备素材 · 已就绪', title: '下一步：描述你想怎么改',
      text: '片段已选定。切到“描述与预检”，填写自由指令、目标描述和保留清单。',
      action: '进入描述与预检', run: function () { setE1Stage('intent'); }
    };
    if (e1Stage === 'intent') {
      if (ai.dirty || !ai.instruction) return {
        eyebrow: '描述与预检', title: '先保存手工意图',
        text: '手工描述只代表你的编辑意图，不是 AI 理解结果；保存后才能进行能力预检。',
        action: '定位自由指令', run: function () { e1Focus('wbAIInstruction'); }
      };
      if (!ai.profiles.length || ai.mode === 'unavailable') return {
        eyebrow: '描述与预检 · 已保存', title: 'AI 理解/编辑当前不可用',
        text: '手工意图已安全保存，但默认能力目录为空，不能预检或提交真实模型任务。',
        action: '查看能力状态', run: function () { e1Focus('wbAIAvailability'); }
      };
      if (!profile) return {
        eyebrow: '描述与预检', title: '选择一次能力预检',
        text: '请选择已发现的理解或编辑能力。选择能力只更新本地表单，不会自动提交任务。',
        action: '定位能力选择', run: function () { e1Focus('wbAIProfile'); }
      };
      if (ai.plan) return {
        eyebrow: '预检已完成', title: '阅读结果并明确确认',
        text: '预检通过后仍需你明确确认；分析接受不等于编辑授权，系统不会代替你提交。',
        action: '查看预检结果', run: function () { e1Focus('wbAIReview'); }
      };
      return {
        eyebrow: '描述与预检', title: '运行能力预检',
        text: '上下文一致后可以进行一次预检。预检本身不发送真实模型请求，也不会产生费用。',
        action: '定位能力预检', run: function () { e1Focus('wbAIPreflight'); }
      };
    }
    if (unknown) return {
      eyebrow: '审阅结果 · 待对账', title: '任务状态未知，先对账',
      text: '上一次提交状态不确定。刷新只读取已有记录，不会自动重提或切换模型。',
      action: '对账任务记录', run: function () { if (byId('wbAIRefreshTasks')) byId('wbAIRefreshTasks').click(); }
    };
    if (!ai.tasks.length) return {
      eyebrow: '审阅结果', title: '暂无任务记录',
      text: '完成明确确认后，任务和私有候选会出现在这里；当前不会自动提交任何任务。',
      action: '对账任务记录', run: function () { if (byId('wbAIRefreshTasks')) byId('wbAIRefreshTasks').click(); }
    };
    var candidateButton = e1TaskButton(/比较私有候选/);
    if (candidateButton) return {
      eyebrow: '审阅结果 · 私有候选', title: '比较原片与私有候选',
      text: '候选仍在私有区。你可以先比较，再单独决定接受或放弃；原工程不会被直接改写。',
      action: '打开候选比较', run: function () { candidateButton.click(); }
    };
    var analysisButton = e1TaskButton(/审阅.*分析/);
    if (analysisButton) return {
      eyebrow: '审阅结果 · 分析建议', title: '先审阅分析建议',
      text: '分析结果需要人工核对。接受理解建议后仍要单独完成编辑预检和确认。',
      action: '审阅分析建议', run: function () { analysisButton.click(); }
    };
    return {
      eyebrow: '审阅结果', title: latest && latest.state ? '任务：' + (AI_STATES[latest.state] || latest.state) : '等待任务结果',
      text: '这里只对账已有任务状态。未知状态不会被隐藏，也不会自动重新提交。',
      action: '对账任务记录', run: function () { if (byId('wbAIRefreshTasks')) byId('wbAIRefreshTasks').click(); }
    };
  }
  function renderE1Guide() {
    var host = byId('wbE1Guide');
    if (!host) return;
    host.hidden = workspaceMode !== 'e1';
    if (host.hidden) return;
    var state = e1GuidanceState();
    byId('wbE1GuideEyebrow').textContent = state.eyebrow;
    byId('wbE1GuideTitle').textContent = state.title;
    byId('wbE1GuideText').textContent = state.text;
    var action = byId('wbE1GuideAction');
    action.textContent = state.action;
    action.disabled = !state.run;
    action.onclick = state.run;
  }
  function applyWorkspace(name, persist) {
    if (!WORKSPACE_MODES.has(name)) name = 'a1';
    workspaceMode = name; root.dataset.workspace = name;
    root.querySelectorAll('button[data-workspace]').forEach(function (node) {
      node.setAttribute('aria-pressed', String(node.dataset.workspace === name));
    });
    var hints = {
      a1: '素材、主预览与 AI 编辑并行', a2: '预览优先，属性按需查看',
      d1: '镜头时间线与候选审阅优先', d2: '原片与私有候选对比优先',
      e1: '一次只处理一个任务'
    };
    byId('wbWorkspaceHint').textContent = hints[name];
    if (name === 'a2') switchPanel('preview');
    if (name === 'd1') byId('wbManualTools').open = true;
    if (['a2', 'd2', 'e1'].includes(name)) byId('wbManualTools').open = false;
    if (name === 'e1') setE1Stage(e1Stage);
    updateSplitterState();
    if (persist !== false) {
      try { localStorage.setItem(STORAGE + 'workspace', name); } catch (_) {}
    }
  }
  function setupSplitters() {
    var primary = byId('wbLayoutPrimary'), vertical = byId('wbPrimarySplitter'), horizontal = byId('wbStageSplitter');
    function bind(node, orientation) {
      var activePointer = null;
      function resize(event) {
        if (event.pointerId !== activePointer) return;
        var rect = primary.getBoundingClientRect();
        setWorkspaceSize(orientation === 'vertical' ? 'ai' : 'stage',
          orientation === 'vertical' ? rect.right - event.clientX : event.clientY - rect.top, false);
      }
      function finish(event) {
        if (event.pointerId !== activePointer) return;
        activePointer = null; root.classList.remove('wb-resizing'); saveWorkspacePrefs();
      }
      node.addEventListener('pointerdown', function (event) {
        if (event.button !== 0) return;
        activePointer = event.pointerId; node.setPointerCapture(event.pointerId);
        root.classList.add('wb-resizing'); event.preventDefault();
      });
      node.addEventListener('pointermove', resize);
      node.addEventListener('pointerup', finish);
      node.addEventListener('pointercancel', finish);
      node.addEventListener('dblclick', resetWorkspaceSizes);
      node.addEventListener('keydown', function (event) {
        var key = orientation === 'vertical' ? 'ai' : 'stage', delta = 0;
        if (orientation === 'vertical' && event.key === 'ArrowLeft') delta = 24;
        if (orientation === 'vertical' && event.key === 'ArrowRight') delta = -24;
        if (orientation === 'horizontal' && event.key === 'ArrowUp') delta = -32;
        if (orientation === 'horizontal' && event.key === 'ArrowDown') delta = 32;
        if (!delta) return;
        event.preventDefault(); setWorkspaceSize(key, workspaceSetting(workspaceMode, key) + delta, true);
      });
    }
    bind(vertical, 'vertical'); bind(horizontal, 'horizontal');
  }
  function previewVisual() {
    return root && byId('wbPreview').querySelector('video, img');
  }
  function applyPreviewView() {
    if (!root) return;
    var preview = byId('wbPreview'), media = previewVisual(), visual = !!media;
    preview.style.setProperty('--wb-anchor-x', (previewView.anchorX * 100).toFixed(2) + '%');
    preview.style.setProperty('--wb-anchor-y', (previewView.anchorY * 100).toFixed(2) + '%');
    preview.classList.toggle('wb-preview-anchor-mode', previewView.anchorMode && visual);
    preview.classList.toggle('wb-preview-anchor-visible', previewView.anchorSet && visual);
    if (media) {
      media.style.transformOrigin = (previewView.anchorX * 100).toFixed(2) + '% ' + (previewView.anchorY * 100).toFixed(2) + '%';
      media.style.transform = 'scale(' + previewView.zoom.toFixed(3) + ')';
    }
    var slider = byId('wbPreviewZoom'), output = byId('wbPreviewZoomValue');
    slider.disabled = !visual; slider.value = String(Math.round(previewView.zoom * 100));
    output.textContent = previewView.zoom === 1 ? '适合' : Math.round(previewView.zoom * 100) + '%';
    byId('wbPreviewFit').disabled = !visual;
    byId('wbPreviewActual').disabled = !visual;
    byId('wbPreviewAnchor').disabled = !visual;
    byId('wbPreviewFit').setAttribute('aria-pressed', String(visual && previewView.zoom === 1 && !previewView.anchorSet));
    byId('wbPreviewAnchor').setAttribute('aria-pressed', String(previewView.anchorMode));
  }
  function setPreviewZoom(value) {
    previewView.zoom = Math.max(1, Math.min(8, Number(value) || 1));
    applyPreviewView();
  }
  function resetPreviewView() {
    previewView = { zoom: 1, anchorX: .5, anchorY: .5, anchorSet: false, anchorMode: false };
    applyPreviewView();
  }
  function setPreviewActualSize() {
    var media = previewVisual(), preview = byId('wbPreview');
    if (!media) return;
    var width = media.videoWidth || media.naturalWidth, height = media.videoHeight || media.naturalHeight;
    if (!width || !height || !preview.clientWidth || !preview.clientHeight) return;
    var fittedWidth = Math.min(preview.clientWidth, preview.clientHeight * width / height);
    setPreviewZoom(width / fittedWidth);
  }
  function setupPreviewView() {
    var preview = byId('wbPreview'), slider = byId('wbPreviewZoom');
    byId('wbPreviewFit').addEventListener('click', resetPreviewView);
    byId('wbPreviewActual').addEventListener('click', setPreviewActualSize);
    byId('wbPreviewAnchor').addEventListener('click', function () {
      if (!previewVisual()) return;
      previewView.anchorMode = !previewView.anchorMode; applyPreviewView();
      if (previewView.anchorMode) announce('在预览画面中点击需要精细查看的位置。');
    });
    slider.addEventListener('input', function () { setPreviewZoom(Number(slider.value) / 100); });
    preview.addEventListener('pointerdown', function (event) {
      if (!previewView.anchorMode || event.button !== 0) return;
      var rect = preview.getBoundingClientRect();
      previewView.anchorX = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width));
      previewView.anchorY = Math.max(0, Math.min(1, (event.clientY - rect.top) / rect.height));
      previewView.anchorSet = true; previewView.anchorMode = false; applyPreviewView();
      announce('检查锚点已设置；缩放只影响当前预览，不会修改视频。');
      event.preventDefault();
    });
    preview.addEventListener('dblclick', resetPreviewView);
    applyPreviewView();
  }
  function remember(key, ids) {
    var pattern = key === 'project' ? /^prj_[0-9a-f]{32}$/ : key === 'jobs' ? /^job_[0-9a-f]{64}$/ :
      key === 'exports' ? /^exp_[0-9a-f]{32}$/ : key === 'exportPending' ? /^(?:pln|req)_[0-9a-f]{32}$/ : null;
    if (!pattern || !Array.isArray(ids)) return;
    var safeIDs = ids.filter(function (id) { return typeof id === 'string' && pattern.test(id); }).slice(-12);
    try { localStorage.setItem(STORAGE + key, JSON.stringify(safeIDs)); return true; }
    catch (_) { return false; }
  }
  function requestID() { return 'req_' + crypto.randomUUID().replace(/-/g, ''); }
  function emptyTracks() { return [{ track_id: 'trk_picture', kind: 'picture', clips: [] }, { track_id: 'trk_audio', kind: 'audio', clips: [] }]; }
  function seconds(value) { return String(Math.floor(value / 1000000)) + (value % 1000000 ? '.' + String(value % 1000000).padStart(6, '0').replace(/0+$/, '') : ''); }
  function microseconds(value) {
    if (!/^(?:0|[1-9][0-9]*)(?:\.[0-9]{1,6})?$/.test(value)) throw new Error('时间需为非负秒数，最多六位小数。');
    var parts = value.split('.'), result = Number(parts[0]) * 1000000 + Number((parts[1] || '').padEnd(6, '0'));
    if (!Number.isSafeInteger(result)) throw new Error('时间超出有效范围。');
    return result;
  }
  function clipID() { return 'clip_' + crypto.randomUUID().replace(/-/g, ''); }
  function schemaVersion() { return project ? project.schema_version : 2; }
  function draftContent() {
    return structuredClone({ tracks: tracks, refs: refs, title: byId('wbProjectTitle').value, profile: byId('wbProfile').value });
  }
  function resetHistory() { undoStack = []; redoStack = []; lastDraft = draftContent(); draftEpoch++; clipSelection = null; }
  function recordChange() {
    var next = draftContent();
    if (lastDraft && JSON.stringify(lastDraft) === JSON.stringify(next)) return;
    if (lastDraft) { undoStack.push(lastDraft); if (undoStack.length > 100) undoStack.shift(); }
    redoStack = []; lastDraft = next; draftEpoch++; dirty = true; aiInvalidate();
  }
  function restoreHistory(redo) {
    if (saving || editing) return;
    var from = redo ? redoStack : undoStack, to = redo ? undoStack : redoStack;
    if (!from.length) return;
    to.push(draftContent());
    var value = from.pop();
    tracks = value.tracks; refs = value.refs;
    byId('wbProjectTitle').value = value.title; byId('wbProfile').value = value.profile;
    lastDraft = draftContent(); draftEpoch++; dirty = true;
    if (!findClip(clipSelection)) clipSelection = null;
    clearPreview(); renderProject(); renderReferences(); renderTimeline();
    refreshClipPreview();
  }
  function refreshClipPreview() {
    var found = findClip(clipSelection);
    if (found) selectAsset(found.clip.asset_id, false, found.clip.clip_id);
    else if (selected) selectAsset(selected.asset_id);
  }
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
            <label class="wb-theme-control"><span>外观</span><select id="wbTheme" aria-label="工作台外观"><optgroup label="浅色"><option value="mica">云母银白</option><option value="cloud">云海蓝白</option><option value="pearl">珍珠暖灰</option><option value="sage">薄雾鼠尾草</option><option value="lilac">月光紫灰</option></optgroup><optgroup label="深色"><option value="navy">海军钢蓝</option><option value="arctic">极地青灰</option></optgroup></select></label>
            <button type="button" id="wbNew" class="wb-button">新建</button>
            <button type="button" id="wbOpen" class="wb-button">打开</button>
            <button type="button" id="wbSaveAs" class="wb-button">另存为</button>
            <button type="button" id="wbUpgrade" class="wb-button" hidden>另存新版</button>
            <button type="button" id="wbSave" class="wb-button wb-primary">保存</button>
            <button type="button" id="wbExport" class="wb-button" disabled>导出</button>
          </div>
        </header>
        <div class="wb-workspace-bar">
          <div class="wb-workspace-presets" role="toolbar" aria-label="工作区">
            <button type="button" class="wb-workspace-button" data-workspace="a1" aria-pressed="true" title="素材、主预览与 AI 编辑并行"><strong>A1</strong><span>编辑</span></button>
            <button type="button" class="wb-workspace-button" data-workspace="a2" aria-pressed="false" title="预览优先，属性按需查看"><strong>A2</strong><span>检查</span></button>
            <button type="button" class="wb-workspace-button" data-workspace="d1" aria-pressed="false" title="镜头时间线与候选审阅优先"><strong>D1</strong><span>故事板</span></button>
            <button type="button" class="wb-workspace-button" data-workspace="d2" aria-pressed="false" title="原片与私有候选对比优先"><strong>D2</strong><span>对比</span></button>
            <button type="button" class="wb-workspace-button" data-workspace="e1" aria-pressed="false" title="一次只处理一个任务"><strong>E1</strong><span>渐进</span></button>
          </div>
          <span id="wbWorkspaceHint" class="wb-workspace-hint">素材、主预览与 AI 编辑并行</span>
          <div class="wb-e1-stages" role="toolbar" aria-label="渐进工作区任务">
            <button type="button" class="wb-workspace-button" data-e1-stage="source" aria-pressed="true" aria-current="step" aria-controls="wbAISourceStageTitle">准备素材</button>
            <button type="button" class="wb-workspace-button" data-e1-stage="intent" aria-pressed="false" aria-current="false" aria-controls="wbAIInstructionStageTitle">描述与预检</button>
            <button type="button" class="wb-workspace-button" data-e1-stage="review" aria-pressed="false" aria-current="false" aria-controls="wbAIResultStageTitle">审阅结果</button>
          </div>
        </div>
        <div id="wbAuth" class="wb-auth" hidden><span>工作台需要管理员登录。</span><button type="button" id="wbLogin" class="wb-button">登录</button><button type="button" id="wbRetry" class="wb-button">重新连接</button></div>
        <div id="wbNotice" class="wb-notice" role="status" aria-live="polite" hidden></div>
        <div id="wbConflict" class="wb-conflict" hidden><span>未保存草稿已保留。可另存为，或放弃草稿并重新载入。</span><button type="button" id="wbReload" class="wb-button">重新载入</button><button type="button" id="wbConflictSaveAs" class="wb-button">另存为</button></div>
        <div class="wb-layout-canvas">
        <div id="wbLayoutPrimary" class="wb-layout-primary">
        <div id="wbPrimarySplitter" class="wb-splitter wb-splitter-vertical" role="separator" aria-label="调整 AI 编辑面板宽度" aria-orientation="vertical" aria-valuemin="300" aria-valuemax="560" aria-valuenow="360" tabindex="0" title="拖动调整面板，双击恢复默认"></div>
        <details id="wbMediaWorkspace" class="wb-support-section wb-media-section" open>
          <summary><span>素材与预览</span><span class="wb-tier-badge">常用</span></summary>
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
            <div class="wb-section-heading wb-preview-heading"><div><h2>预览</h2><span id="wbPreviewKind" class="wb-muted">未选择素材</span></div><div class="wb-preview-tools" role="toolbar" aria-label="预览视口工具"><button type="button" id="wbPreviewFit" class="wb-icon-button" aria-label="适合窗口" aria-pressed="true" title="适合窗口并清除检查锚点">⊡</button><button type="button" id="wbPreviewActual" class="wb-icon-button" aria-label="按原始像素显示" title="按原始像素显示">1:1</button><button type="button" id="wbPreviewAnchor" class="wb-icon-button" aria-label="设置检查锚点" aria-pressed="false" title="在画面上设置缩放锚点">⌾</button><label for="wbPreviewZoom">缩放</label><input id="wbPreviewZoom" type="range" min="100" max="800" step="1" value="100" aria-label="预览缩放"><output id="wbPreviewZoomValue" for="wbPreviewZoom">适合</output></div></div>
            <div id="wbPreview" class="wb-preview"></div>
            <div id="wbPreviewActions" class="wb-preview-actions"></div>
          </section>
         <aside class="wb-inspector wb-pane" aria-label="工程与素材属性">
            <div class="wb-section-heading"><h2>属性</h2></div>
            <label class="wb-field-label" for="wbProfile">画布</label><select id="wbProfile"><option value="landscape_1080p_30">横屏 · 1920 × 1080</option><option value="portrait_1080p_30">竖屏 · 1080 × 1920</option></select>
            <div class="wb-profile-info">30 fps <span>·</span> 等比适配</div>
            <div id="wbSelectedDetails" class="wb-details"><p class="wb-muted">未选择素材</p></div>
            <button type="button" id="wbAddAsset" class="wb-button wb-primary wb-add" disabled>加入工程</button>
            <dl class="wb-project-details"><dt>工程 ID</dt><dd id="wbProjectID">未保存</dd><dt>版本</dt><dd id="wbRevision">—</dd></dl>
            <section id="wbA2Diagnostics" class="wb-a2-diagnostics" aria-label="检查摘要">
              <div class="wb-section-heading"><h3>检查摘要</h3><span class="wb-tier-badge">只读</span></div>
              <dl>
                <dt>素材</dt><dd id="wbA2Source">未选择</dd>
                <dt>画布</dt><dd id="wbA2Canvas">横屏 · 1920 × 1080 · 30 fps</dd>
                <dt>工程</dt><dd id="wbA2Project">未保存</dd>
                <dt>任务</dt><dd id="wbA2TaskSummary">0 项 · 0 项进行中</dd>
              </dl>
              <button type="button" id="wbA2ShowTasks" class="wb-button">查看本地任务</button>
            </section>
          </aside>
        </div>
        </details>
        </div>
        <div id="wbStageSplitter" class="wb-splitter wb-splitter-horizontal" role="separator" aria-label="调整主工作区高度" aria-orientation="horizontal" aria-valuemin="430" aria-valuemax="900" aria-valuenow="620" tabindex="0" title="拖动调整主工作区，双击恢复默认"></div>
        </div>
        <details id="wbManualTools" class="wb-support-section">
          <summary><span>手工精修</span><span class="wb-tier-badge">高级</span></summary>
          <div class="wb-support-body">
         <section class="wb-timeline" aria-label="片段准备">
          <div class="wb-section-heading"><h2>片段准备 <span id="wbTimelineSummary">0 秒</span></h2>
            <div class="wb-timeline-actions">
              <button type="button" id="wbUndo" class="wb-icon-button" title="撤销" aria-label="撤销">↶</button>
              <button type="button" id="wbRedo" class="wb-icon-button" title="重做" aria-label="重做">↷</button>
              <button type="button" id="wbAddClip" class="wb-button" disabled>添加片段</button>
            </div>
          </div>
          <div id="wbD1Navigator" class="wb-d1-navigator" aria-label="故事板镜头导航">
            <button type="button" id="wbD1Previous" class="wb-icon-button" aria-label="上一镜头" title="上一镜头">←</button>
            <div class="wb-d1-current">
              <strong id="wbD1Position">暂无画面片段</strong>
              <span id="wbD1Details" class="wb-muted">添加片段后可逐个检查源区间</span>
            </div>
            <button type="button" id="wbD1Next" class="wb-icon-button" aria-label="下一镜头" title="下一镜头">→</button>
            <button type="button" id="wbD1Adjust" class="wb-button">调整源区间</button>
          </div>
          <div id="wbTracks" class="wb-tracks"></div>
          <div id="wbClipInspector" class="wb-clip-inspector" hidden></div>
        </section>
        <section class="wb-project-assets" aria-label="工程素材">
          <div class="wb-section-heading"><h2>工程素材 <span id="wbRefCount">0</span></h2><span class="wb-muted" id="wbProjectSummary">尚未添加素材</span></div>
          <div id="wbReferences" class="wb-reference-list"></div>
        </section>
          </div>
        </details>
        <details id="wbTaskCenter" class="wb-support-section">
          <summary><span>导出与本地任务</span><span class="wb-tier-badge">辅助</span></summary>
          <div class="wb-support-body">
        <section class="wb-jobs" aria-label="本地任务">
          <div class="wb-section-heading"><h2>本地任务 <span id="wbJobCount">0</span></h2><button type="button" id="wbClearJobs" class="wb-button">清除已结束记录</button></div>
          <div id="wbExportPending" class="wb-export-pending" role="status" hidden><span id="wbExportPendingText"></span><button type="button" id="wbExportRetry" class="wb-button">检查导出提交</button></div>
          <div id="wbJobList" class="wb-job-list" aria-live="polite"><p class="wb-muted">暂无任务</p></div>
        </section>
          </div>
        </details>
      </div>`;
    byId('wbProjectTitle').addEventListener('input', changed);
    byId('wbTheme').addEventListener('change', function () { applyWorkbenchTheme(this.value, true); });
    byId('wbProfile').addEventListener('change', changed);
    byId('wbNew').addEventListener('click', newProject);
    byId('wbOpen').addEventListener('click', openProjectDialog);
    byId('wbSave').addEventListener('click', function () { saveProject(false); });
    byId('wbExport').addEventListener('click', planExport);
    byId('wbExportRetry').addEventListener('click', submitExport);
    byId('wbSaveAs').addEventListener('click', function () { saveProject(true); });
    byId('wbUpgrade').addEventListener('click', function () { saveProject(true, true); });
    byId('wbUndo').addEventListener('click', function () { restoreHistory(false); });
    byId('wbRedo').addEventListener('click', function () { restoreHistory(true); });
    byId('wbAddClip').addEventListener('click', function () { if (selected) openClipEditor(null, selected.asset_id); });
    byId('wbD1Previous').addEventListener('click', function () { moveD1Selection(-1); });
    byId('wbD1Next').addEventListener('click', function () { moveD1Selection(1); });
    byId('wbD1Adjust').addEventListener('click', function () { if (clipSelection) openClipEditor(clipSelection); });
    byId('wbA2ShowTasks').addEventListener('click', openTaskDiagnostics);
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
    root.querySelectorAll('button[data-workspace]').forEach(function (node) {
      node.addEventListener('click', function () { applyWorkspace(node.dataset.workspace, true); });
    });
    root.querySelectorAll('button[data-e1-stage]').forEach(function (node) {
      node.addEventListener('click', function () { setE1Stage(node.dataset.e1Stage); });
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
      if (dirty || saving || importing || ai.dirty || ai.busy) { event.preventDefault(); event.returnValue = ''; }
    });
    renderEmptyPreview();
    aiMount();
    mounted = true;
    applyWorkbenchTheme(workbenchTheme, false);
    setupSplitters(); setupPreviewView(); applyWorkspace(workspaceMode, false);
    resetHistory(); renderReferences(); renderProject(); renderTimeline();
  }
  function switchPanel(name) {
    root.querySelector('.wb-workspace').dataset.panel = name;
    root.querySelectorAll('button[data-panel]').forEach(function (node) { node.setAttribute('aria-pressed', String(node.dataset.panel === name)); });
  }
  function changed() { if (!saving && !editing) { recordChange(); renderProject(); } }
  function renderProject() {
    aiSync();
    byId('wbSaveState').textContent = saving ? '正在保存…' : conflict ? '保存冲突 · 草稿保留' : dirty ? '有未保存更改' : project ? '已保存' : '尚未保存';
    byId('wbSaveState').classList.toggle('is-dirty', dirty);
    byId('wbProjectID').textContent = project ? project.project_id : '未保存';
    byId('wbRevision').textContent = project ? String(project.revision) : '—';
    ['wbSave', 'wbSaveAs', 'wbUpgrade', 'wbNew', 'wbOpen', 'wbProjectTitle', 'wbProfile', 'wbReload', 'wbConflictSaveAs'].forEach(function (id) { byId(id).disabled = saving || editing; });
    byId('wbUpgrade').hidden = schemaVersion() !== 1;
    byId('wbConflict').hidden = !conflict;
    renderExportState();
    renderAddState();
    renderTimeline();
    renderA2Diagnostics();
  }

  function renderA2Diagnostics() {
    if (!byId('wbA2Diagnostics')) return;
    var canvas = byId('wbProfile').value === 'portrait_1080p_30' ? '竖屏 · 1080 × 1920 · 30 fps' : '横屏 · 1920 × 1080 · 30 fps';
    var source = selected ? (LABELS[selected.kind] + ' · ' + selected.asset_id) : '未选择';
    var projectState = conflict ? '保存冲突 · 草稿保留' : project ?
      ('已保存 · r' + project.revision + (dirty ? ' · 有未保存更改' : '')) :
      (dirty ? '未保存 · 有未保存更改' : '未保存');
    var activeJobs = Array.from(jobs.values()).filter(function (entry) { return !TERMINAL.has(entry.job.state); }).length;
    byId('wbA2Source').textContent = source;
    byId('wbA2Canvas').textContent = canvas;
    byId('wbA2Project').textContent = projectState;
    byId('wbA2TaskSummary').textContent = jobs.size + ' 项 · ' + activeJobs + ' 项进行中';
  }

  function openTaskDiagnostics() {
    var center = byId('wbTaskCenter');
    center.open = true;
    center.scrollIntoView({ block: 'start' });
  }
  function cleanExportProject() { return project && !dirty && !saving && !editing && !conflict; }
  function renderExportState() {
    byId('wbExport').disabled = !cleanExportProject() || exportPlanning || exportSubmitting || !!pendingExport;
    byId('wbExport').title = cleanExportProject() ? '检查并确认本地导出' : '请先保存工程及所有更改';
    byId('wbExportPending').hidden = !pendingExport;
    byId('wbExportRetry').disabled = exportSubmitting;
    byId('wbExportPendingText').textContent = exportSubmitting ? '正在确认导出提交…' :
      '提交结果尚未确认。检查将复用原请求，不会创建重复导出。';
  }
  function exactKeys(value, keys) {
    return value && typeof value === 'object' && !Array.isArray(value) &&
      Object.keys(value).length === keys.length && keys.every(function (key) { return Object.prototype.hasOwnProperty.call(value, key); });
  }
  function exportEnvelope(result, expectedID, expectedRequest) {
    var job = result && result.job, error = result && result.error;
    if (!exactKeys(result, ['job', 'error']) ||
        !exactKeys(job, ['job_id', 'operation', 'state', 'stage', 'progress', 'asset_ids', 'project_id', 'request_id', 'created_at', 'updated_at']) ||
        !/^exp_[0-9a-f]{32}$/.test(job.job_id) || job.operation !== 'export' || !EXPORT_STATES.has(job.state) ||
        (expectedID && job.job_id !== expectedID) || (expectedRequest && job.request_id !== expectedRequest) ||
        !Array.isArray(job.asset_ids) || job.asset_ids.some(function (id) { return !/^ast_[0-9a-f]{32}$/.test(id); }) ||
        (job.state === 'succeeded' && job.asset_ids.length !== 1) ||
        (error !== null && !exactKeys(error, ['code', 'stage', 'message', 'retryable', 'field']))) throw failure('network');
    return result;
  }
  async function planExport() {
    if (!cleanExportProject() || exportPlanning || exportSubmitting || pendingExport) return;
    var target = project, epoch = generation, draft = draftEpoch;
    exportPlanning = true; renderExportState();
    try {
      var plan = await json('/export-plans', { method: 'POST', json: { project_id: target.project_id, expected_revision: target.revision } });
      if (!active || epoch !== generation) return;
      if (!cleanExportProject() || project !== target || draftEpoch !== draft) throw failure('conflict');
      if (!exactKeys(plan, ['contract_version', 'plan_id', 'project_id', 'project_revision', 'snapshot_sha256', 'output_profile', 'duration_us', 'has_audio', 'warnings', 'created_at', 'expires_at']) ||
          plan.contract_version !== 1 || !/^pln_[0-9a-f]{32}$/.test(plan.plan_id) ||
          plan.project_id !== target.project_id || plan.project_revision !== target.revision ||
          !exactKeys(plan.output_profile, ['profile_id', 'canvas', 'fps', 'fit_mode']) ||
          plan.output_profile.profile_id !== target.output_profile.profile_id ||
          !exactKeys(plan.output_profile.canvas, ['width', 'height']) ||
          plan.output_profile.canvas.width !== target.output_profile.canvas.width ||
          plan.output_profile.canvas.height !== target.output_profile.canvas.height ||
          !exactKeys(plan.output_profile.fps, ['num', 'den']) || plan.output_profile.fps.num !== 30 ||
          plan.output_profile.fps.den !== 1 || plan.output_profile.fit_mode !== 'contain' ||
          !Number.isSafeInteger(plan.duration_us) || plan.duration_us <= 0 || typeof plan.has_audio !== 'boolean' ||
          !Array.isArray(plan.warnings) || plan.warnings.some(function (code) { return !['black_tail', 'audio_gain_above_unity'].includes(code); })) throw failure('internal');
      var body = showDialog('确认本地导出'), ownDialog = dialog;
      var summary = element('dl', 'wb-export-plan'); summary.id = 'wbExportPlan';
      [['画布', plan.output_profile.canvas.width + ' × ' + plan.output_profile.canvas.height + ' · 30 fps · MP4'],
        ['时长', seconds(plan.duration_us) + ' 秒'], ['音频', plan.has_audio ? '含音频' : '无音频'],
        ['工程版本', String(plan.project_revision)]].forEach(function (entry) {
        summary.append(element('dt', '', entry[0]), element('dd', '', entry[1]));
      });
      plan.warnings.forEach(function (code) {
        summary.append(element('dt', '', '注意'), element('dd', '', code === 'black_tail' ?
          '音频超出画面部分将使用黑画面。' : '部分片段音量增益高于原始音量。'));
      });
      var status = element('p', 'wb-error-text'); status.setAttribute('role', 'status');
      var actions = element('div', 'wb-export-actions');
      var cancel = button('取消', closeDialog); cancel.id = 'wbExportPlanCancel';
      var confirm = button('确认导出', function () {
        if (dialog !== ownDialog || confirm.disabled || pendingExport || exportSubmitting) return;
        if (!cleanExportProject() || project !== target || draftEpoch !== draft) {
          status.textContent = '工程已变化，请关闭并重新检查导出。'; confirm.disabled = true; return;
        }
        pendingExport = { plan_id: plan.plan_id, idempotency_key: requestID() };
        confirm.disabled = true; closeDialog(); submitExport();
      }, 'wb-primary');
      confirm.id = 'wbExportConfirm';
      actions.append(cancel, confirm); body.append(summary, status, actions);
    } catch (error) { report(error); }
    finally { exportPlanning = false; renderExportState(); }
  }
  async function submitExport() {
    if (!pendingExport || exportSubmitting) return;
    var intent = pendingExport;
    // Persist only opaque intent IDs before the POST, so lost acknowledgements
    // can be reconciled explicitly with the same idempotency key after refresh.
    if (!remember('exportPending', [intent.plan_id, intent.idempotency_key])) {
      report(failure('storage_unavailable')); renderExportState(); return;
    }
    exportSubmitting = true; renderExportState();
    try {
      var result = exportEnvelope(await json('/exports', { method: 'POST', json: intent }), null, intent.idempotency_key);
      if (!trackJob(result)) throw failure('storage_unavailable');
      pendingExport = null; remember('exportPending', []);
      announce('导出已受理，可在本地任务中查看成片。');
    } catch (error) {
      // Preflight conflict is returned only after the server has checked for
      // the original receipt. Auth/admission failures cannot prove absence.
      if (error.status === 409 && error.code === 'conflict' && error.stage === 'preflight') {
        pendingExport = null; remember('exportPending', []); report(error);
      } else {
        announce('提交结果尚未确认，请检查原导出请求；不会自动重新提交。', true);
        if (error.code === 'auth_required' || error.code === 'forbidden') report(error);
      }
    } finally { exportSubmitting = false; renderExportState(); }
  }
  function renderAddState() {
    aiRender();
    var exists = selected && refs.some(function (ref) { return ref.asset_id === selected.asset_id; });
    var canPrepare = selected && selected.state === 'ready' && !unavailable.has(selected.asset_id) &&
      (schemaVersion() !== 1 || selected.kind === 'video');
    if (!manualToolsAutoOpened && canPrepare) {
      byId('wbManualTools').open = true; manualToolsAutoOpened = true;
    }
    byId('wbAddAsset').disabled = saving || editing || !selected || selected.state !== 'ready' || !!exists || unavailable.has(selected.asset_id);
    byId('wbAddAsset').textContent = exists ? '已在工程中' : '加入工程';
    byId('wbAddClip').disabled = saving || editing || !selected || selected.state !== 'ready' || unavailable.has(selected.asset_id) || (schemaVersion() === 1 && selected.kind !== 'video');
    root.querySelectorAll('.wb-relink').forEach(function (node) { node.disabled = !canRelink(node.dataset.assetId); });
  }
  function canRelink(id) {
    return !saving && !editing && selected && selected.state === 'ready' &&
      selected.asset_id !== id && !unavailable.has(selected.asset_id);
  }
  function newProject() {
    if (saving || editing || aiUnsaved() || (dirty && !window.confirm('放弃未保存草稿并新建工程？'))) return;
    project = null; refs = []; tracks = emptyTracks(); dirty = false; conflict = false; unavailable.clear();
    selection++; selected = null; clearPreview(); renderDetails();
    latestProject = ''; remember('project', []);
    byId('wbProjectTitle').value = '未命名工程'; byId('wbProfile').value = 'landscape_1080p_30';
    resetHistory();
    renderAssets();
    renderReferences(); renderProject(); announce('');
  }
  function rememberProject() {
    latestProject = project.project_id; remember('project', [latestProject]);
  }
  async function saveProject(asCopy, upgrade) {
    if (saving || editing || ai.busy || (asCopy && aiUnsaved())) return;
    var title = byId('wbProjectTitle').value.trim();
    if (!title || title.length > 200 || /[\u0000-\u001f\u007f]/.test(title)) { announce('请输入有效工程名称（1–200 字）。', true); return; }
    saving = true; renderProject(); renderReferences();
    var target = project, wantedRefs = structuredClone(refs), wantedProfile = profile(byId('wbProfile').value);
    var wantedTracks = structuredClone(tracks), epoch = generation, wantedVersion = upgrade ? 2 : schemaVersion();
    try {
      if (upgrade) {
        var verified = new Map();
        for (var ref of wantedRefs) verified.set(ref.asset_id, await verifiedAsset(ref.asset_id, wantedRefs));
        wantedTracks.forEach(function (track) { track.clips.forEach(function (clip) {
          var asset = verified.get(clip.asset_id);
          clip.audio = audioSettings(asset);
        }); });
        validateTimeline(wantedTracks, wantedRefs, verified, emptyTracks(), 2);
      }
      if (!active || epoch !== generation) throw failure('conflict');
      if (!target || asCopy) {
        target = await json('/projects', { method: 'POST', json: { title: title, output_profile: wantedProfile, schema_version: wantedVersion } });
        if (asCopy && (!active || epoch !== generation)) throw failure('conflict');
        if (!asCopy) { project = target; rememberProject(); }
      }
      var document = Object.assign({}, target, { title: title, output_profile: wantedProfile, asset_refs: wantedRefs, tracks: wantedTracks });
      var saved = await json('/projects/' + target.project_id, { method: 'PUT', json: { expected_revision: target.revision, document: document } });
      if (asCopy && (!active || epoch !== generation)) throw failure('conflict');
      project = saved; refs = structuredClone(saved.asset_refs); tracks = structuredClone(saved.tracks); dirty = false; conflict = false; rememberProject();
      byId('wbProjectTitle').value = saved.title;
      if (upgrade) resetHistory(); else lastDraft = draftContent();
      announce(asCopy ? '工程已另存。' : '工程已保存。');
    } catch (error) {
      dirty = true;
      if (error.code === 'conflict' || error.code === 'network') conflict = !!project;
      report(error);
    } finally { saving = false; renderProject(); renderReferences(); }
  }
  async function loadProject(id) {
    if (saving || editing || aiUnsaved()) return;
    saving = true; renderProject();
    try {
      var loaded = await json('/projects/' + id);
      project = loaded; refs = structuredClone(loaded.asset_refs); tracks = structuredClone(loaded.tracks); dirty = false; conflict = false; rememberProject();
      byId('wbProjectTitle').value = loaded.title; byId('wbProfile').value = loaded.output_profile.profile_id;
      resetHistory();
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
      if (project && project.project_id === projectID && project.revision === revision) { renderReferences(); renderAddState(); renderTimeline(); }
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
      var replace = button('⇄', function () { openRelink(ref.asset_id); }, 'wb-icon-button wb-relink');
      replace.dataset.assetId = ref.asset_id; replace.title = '用当前所选素材替换此引用';
      replace.setAttribute('aria-label', '替换工程素材 ' + ref.asset_id); replace.disabled = !canRelink(ref.asset_id);
      item.append(replace);
      var remove = button('×', function () {
        if (saving || editing || tracks.some(function (track) { return track.clips.some(function (clip) { return clip.asset_id === ref.asset_id; }); })) return;
        refs.splice(index, 1); changed(); renderReferences(); renderAddState();
      }, 'wb-icon-button');
      var used = tracks.some(function (track) { return track.clips.some(function (clip) { return clip.asset_id === ref.asset_id; }); });
      remove.setAttribute('aria-label', '从工程移除 ' + ref.asset_id); remove.title = used ? '请先移除引用此素材的片段' : '从工程移除引用'; remove.disabled = saving || editing || used;
      item.append(remove); list.append(item);
    });
  }
  function addSelected() {
    if (saving || editing || !selected || selected.state !== 'ready' || unavailable.has(selected.asset_id) ||
        refs.some(function (ref) { return ref.asset_id === selected.asset_id; })) {
      renderAddState();
      return;
    }
    refs.push({ asset_id: selected.asset_id, kind: selected.kind, digest: selected.content_sha256 });
    changed(); renderReferences(); renderAddState(); announce('素材已加入工程，尚未保存。');
  }
  function openRelink(sourceID) {
    if (!canRelink(sourceID)) return;
    var source = refs.find(function (ref) { return ref.asset_id === sourceID; });
    if (!source) return;
    var replacement = { asset_id: selected.asset_id, kind: selected.kind, digest: selected.content_sha256 };
    var affected = tracks.flatMap(function (track) { return track.clips; }).filter(function (clip) { return clip.asset_id === sourceID; });
    var epoch = draftEpoch, lifecycle = generation, body = showDialog('替换工程素材'), ownDialog = dialog;
    var summary = element('dl', 'wb-relink-summary');
    [['原素材', sourceID], ['替换素材', replacement.asset_id], ['受影响片段', String(affected.length)]].forEach(function (entry) {
      summary.append(element('dt', '', entry[0]), element('dd', '', entry[1]));
    });
    var status = element('p', 'wb-error-text'); status.setAttribute('role', 'status');
    var confirm = button('确认替换', async function () {
      if (confirm.disabled) return;
      confirm.disabled = true;
      try {
        if (epoch !== draftEpoch || lifecycle !== generation) throw failure('conflict');
        var asset = await verifiedAsset(replacement.asset_id, [replacement]);
        if (asset.kind !== source.kind) throw new Error('替换素材类型必须与原素材一致。');
        // Schema 1 has no persisted audio presence: require both verified sources.
        if (schemaVersion() === 1 && affected.length) {
          var original = await verifiedAsset(sourceID);
          if (original.metadata.audio_streams !== asset.metadata.audio_streams) throw new Error('替换素材音轨数量与原素材不一致。');
        }
        if (dialog !== ownDialog || epoch !== draftEpoch || lifecycle !== generation) return;
        var ok = await commitTimeline(function (next, nextRefs) {
          var oldIndex = nextRefs.findIndex(function (ref) { return ref.asset_id === sourceID; });
          nextRefs.splice(oldIndex, 1);
          if (!nextRefs.some(function (ref) { return ref.asset_id === replacement.asset_id; })) nextRefs.splice(oldIndex, 0, replacement);
          next.forEach(function (track) { track.clips.forEach(function (clip) {
            if (clip.asset_id === sourceID) clip.asset_id = replacement.asset_id;
          }); });
        }, affected.length ? affected[0].clip_id : null);
        if (dialog !== ownDialog) return;
        if (ok) { closeDialog(); announce('素材引用已替换，原文件保持不变。'); }
        else status.textContent = byId('wbNotice').textContent;
      } catch (error) {
        if (dialog === ownDialog) status.textContent = error.code ? message(error) : error.message;
      } finally { if (dialog === ownDialog) confirm.disabled = false; }
    }, 'wb-primary');
    confirm.id = 'wbRelinkConfirm';
    body.append(summary, status, confirm);
    confirm.focus();
  }
  function findClip(id, source) {
    for (var track of source || tracks) {
      var index = track.clips.findIndex(function (clip) { return clip.clip_id === id; });
      if (index >= 0) return { track: track, index: index, clip: track.clips[index] };
    }
    return null;
  }
  function pictureStarts(source) {
    var start = 0;
    source[0].clips.forEach(function (clip) { clip.timeline_start_us = start; start += clip.duration_us; });
    source[1].clips.sort(function (a, b) { return a.timeline_start_us - b.timeline_start_us; });
  }
  async function verifiedAsset(id, references) {
    var asset = await json('/assets/' + id), reference = (references || refs).find(function (ref) { return ref.asset_id === id; });
    if (asset.state !== 'ready' || asset.asset_id !== id ||
        (reference && (reference.digest !== asset.content_sha256 || reference.kind !== asset.kind))) throw failure('conflict');
    audioSettings(asset);
    return asset;
  }
  function audioSettings(asset) {
    var metadata = asset.metadata || {};
    if (!Number.isInteger(metadata.video_streams) || metadata.video_streams !== (asset.kind === 'audio' ? 0 : 1) ||
        !Number.isInteger(metadata.audio_streams) || ![0, 1].includes(metadata.audio_streams) ||
        (asset.kind === 'image' && metadata.audio_streams !== 0) || (asset.kind === 'audio' && metadata.audio_streams !== 1) ||
        (asset.kind !== 'image' && (!Number.isSafeInteger(metadata.duration_us) || metadata.duration_us <= 0))) throw failure('conflict');
    return metadata.audio_streams ? { muted: false, gain_milli: 1000 } : null;
  }
  function validateTimeline(next, references, verified, previous, version) {
    var ids = new Set(), refMap = new Map(references.map(function (ref) { return [ref.asset_id, ref]; }));
    next.forEach(function (track, trackIndex) {
      if (track.clips.length > 20) throw new Error('每条轨道最多 20 个片段。');
      var end = 0;
      track.clips.forEach(function (clip) {
        var ref = refMap.get(clip.asset_id), old = findClip(clip.clip_id, previous);
        if (!ref || ids.has(clip.clip_id)) throw new Error('片段引用或标识无效。');
        ids.add(clip.clip_id);
        if ((trackIndex === 0 && !['image', 'video'].includes(ref.kind)) || (trackIndex === 1 && ref.kind !== 'audio') ||
            (version === 1 && (ref.kind !== 'video' || trackIndex !== 0))) throw new Error('此轨道不支持所选素材。');
        if (![clip.source_in_us, clip.source_out_us, clip.duration_us, clip.timeline_start_us].every(Number.isSafeInteger) ||
            clip.source_in_us < 0 || clip.duration_us <= 0 || clip.source_out_us - clip.source_in_us !== clip.duration_us ||
            clip.timeline_start_us < end || (trackIndex === 0 && clip.timeline_start_us !== end)) throw new Error('片段区间无效或音频位置重叠。');
        if (ref.kind === 'image' && (clip.source_in_us !== 0 || clip.duration_us < 500000 || clip.duration_us > 30000000)) throw new Error('图片时长需为 0.5–30 秒。');
        if (version === 2 && clip.audio !== null &&
            (typeof clip.audio.muted !== 'boolean' || !Number.isInteger(clip.audio.gain_milli) || clip.audio.gain_milli < 0 || clip.audio.gain_milli > 2000)) throw new Error('音量需为 0–2000 的整数。');
        var asset = verified.get(clip.asset_id);
        if (asset) {
          var expectedAudio = audioSettings(asset);
          if (asset.kind !== 'image' && clip.source_out_us > asset.metadata.duration_us) throw new Error('片段超出素材原始时长。');
          if (version === 2 && (clip.audio === null) !== (expectedAudio === null)) throw new Error('音频设置与素材音轨不一致。');
        } else if (!old || old.track.kind !== track.kind || JSON.stringify(old.clip) !== JSON.stringify(clip)) throw failure('conflict');
        end = clip.timeline_start_us + clip.duration_us;
        if (end > 120000000) throw new Error('工程总时长不能超过 120 秒。');
      });
    });
  }
  async function commitTimeline(mutator, wantedSelection) {
    if (saving || editing) return false;
    var epoch = draftEpoch, lifecycle = generation, next = structuredClone(tracks), nextRefs = structuredClone(refs);
    var applied = false;
    editing = true; renderProject(); renderReferences();
    try {
      mutator(next, nextRefs);
      pictureStarts(next);
      var verified = new Map();
      for (var ref of nextRefs) {
        var oldRef = refs.find(function (previousRef) { return previousRef.asset_id === ref.asset_id; });
        if (!oldRef || oldRef.digest !== ref.digest || oldRef.kind !== ref.kind) verified.set(ref.asset_id, await verifiedAsset(ref.asset_id, nextRefs));
      }
      for (var track of next) for (var clip of track.clips) {
        var old = findClip(clip.clip_id);
        if ((!old || old.track.kind !== track.kind || JSON.stringify(old.clip) !== JSON.stringify(clip)) && !verified.has(clip.asset_id)) {
          verified.set(clip.asset_id, await verifiedAsset(clip.asset_id, nextRefs));
        }
      }
      validateTimeline(next, nextRefs, verified, tracks, schemaVersion());
      if (!active || epoch !== draftEpoch || lifecycle !== generation) throw failure('conflict');
      tracks = next; refs = nextRefs; clipSelection = wantedSelection || null;
      recordChange(); clearPreview(); renderReferences(); announce('片段草稿已更新。'); applied = true;
      return true;
    } catch (error) {
      if (error.code) report(error); else announce(error.message, true);
      return false;
    } finally { editing = false; renderProject(); renderReferences(); if (applied) refreshClipPreview(); }
  }
  function renderTimeline() {
    aiRender();
    var container = byId('wbTracks');
    if (!container) return;
    byId('wbUndo').disabled = saving || editing || !undoStack.length;
    byId('wbRedo').disabled = saving || editing || !redoStack.length;
    var end = Math.max(0, ...tracks.flatMap(function (track) { return track.clips.map(function (clip) { return clip.timeline_start_us + clip.duration_us; }); }));
    if (!manualToolsAutoOpened && tracks.some(function (track) { return track.clips.length; })) {
      byId('wbManualTools').open = true; manualToolsAutoOpened = true;
    }
    byId('wbTimelineSummary').textContent = seconds(end) + ' 秒 · v' + schemaVersion();
    renderD1Navigator();
    container.replaceChildren();
    tracks.forEach(function (track, trackIndex) {
      var row = element('div', 'wb-track'), label = element('h3', '', trackIndex ? '独立音频' : '画面');
      var list = element('div', 'wb-clip-list');
      list.setAttribute('aria-label', trackIndex ? '独立音频片段' : '画面片段');
      if (!track.clips.length) list.append(element('span', 'wb-muted', '无片段'));
      track.clips.forEach(function (clip, index) {
        var ref = refs.find(function (ref) { return ref.asset_id === clip.asset_id; });
        var choose = button('', function () { selectTimelineClip(clip.clip_id); }, 'wb-clip');
        choose.dataset.clipId = clip.clip_id; choose.disabled = saving || editing;
        choose.setAttribute('aria-pressed', String(clipSelection === clip.clip_id));
        choose.append(element('strong', '', (index + 1) + ' · ' + LABELS[ref && ref.kind]),
          element('span', '', seconds(clip.timeline_start_us) + '–' + seconds(clip.timeline_start_us + clip.duration_us) + ' 秒'),
          element('span', 'wb-muted', '源 ' + seconds(clip.source_in_us) + '–' + seconds(clip.source_out_us) + ' 秒'));
        if (unavailable.has(clip.asset_id)) choose.append(element('span', 'wb-error-text', unavailable.get(clip.asset_id)));
        list.append(choose);
      });
      row.append(label, list); container.append(row);
    });
    var inspector = byId('wbClipInspector'), found = findClip(clipSelection);
    inspector.replaceChildren(); inspector.hidden = !found;
    if (!found) return;
    var clip = found.clip, ref = refs.find(function (ref) { return ref.asset_id === clip.asset_id; });
    var title = element('span', 'wb-muted', (found.track.kind === 'picture' ? '画面' : '独立音频') + ' · ' + LABELS[ref.kind] + ' · ' + seconds(clip.duration_us) + ' 秒');
    var edit = button('调整区间', function () { openClipEditor(clip.clip_id); });
    edit.id = 'wbEditClip';
    var duplicate = button('⧉', function () { openClipEditor(clip.clip_id, null, true); }, 'wb-icon-button');
    duplicate.id = 'wbDuplicateClip'; duplicate.title = '复制片段'; duplicate.setAttribute('aria-label', '复制片段');
    [edit, duplicate].forEach(function (node) { node.disabled = saving || editing || unavailable.has(clip.asset_id); });
    inspector.append(title, edit, duplicate);
    if (found.track.kind === 'picture') [-1, 1].forEach(function (direction) {
      var move = button(direction < 0 ? '←' : '→', function () {
        commitTimeline(function (next) {
          var current = findClip(clip.clip_id, next), items = current.track.clips;
          items.splice(current.index + direction, 0, items.splice(current.index, 1)[0]);
        }, clip.clip_id);
      }, 'wb-icon-button');
      move.id = direction < 0 ? 'wbMoveLeft' : 'wbMoveRight';
      move.title = direction < 0 ? '向前移动片段' : '向后移动片段'; move.setAttribute('aria-label', move.title);
      move.disabled = saving || editing || (direction < 0 ? found.index === 0 : found.index === found.track.clips.length - 1);
      inspector.append(move);
    });
    var remove = button('×', function () {
      commitTimeline(function (next) {
        var current = findClip(clip.clip_id, next); current.track.clips.splice(current.index, 1);
      });
    }, 'wb-icon-button');
    remove.id = 'wbRemoveClip'; remove.title = '移除片段'; remove.setAttribute('aria-label', '移除片段'); remove.disabled = saving || editing;
    inspector.append(remove);
    if (clip.audio) inspector.append(element('span', 'wb-muted', clip.audio.muted ? '静音' : '音量 ' + clip.audio.gain_milli + ' / 1000'));
  }
  function selectTimelineClip(id) {
    var found = findClip(id);
    if (!found) return;
    clipSelection = found.clip.clip_id;
    renderTimeline();
    selectAsset(found.clip.asset_id, false, found.clip.clip_id);
    switchPanel('preview');
  }
  function renderD1Navigator() {
    var picture = tracks[0] && tracks[0].clips || [];
    var index = picture.findIndex(function (clip) { return clip.clip_id === clipSelection; });
    var clip = index >= 0 ? picture[index] : null;
    var ref = clip && refs.find(function (item) { return item.asset_id === clip.asset_id; });
    byId('wbD1Position').textContent = clip ? '镜头 ' + (index + 1) + ' / ' + picture.length :
      picture.length ? '请选择镜头 · 共 ' + picture.length + ' 个' : '暂无画面片段';
    byId('wbD1Details').textContent = clip ?
      ((LABELS[ref && ref.kind] || '素材') + ' · 源 ' + seconds(clip.source_in_us) + '–' + seconds(clip.source_out_us) +
       ' 秒 · 时间线 ' + seconds(clip.timeline_start_us) + '–' + seconds(clip.timeline_start_us + clip.duration_us) + ' 秒') :
      '添加片段后可逐个检查源区间';
    byId('wbD1Previous').disabled = saving || editing || index <= 0;
    byId('wbD1Next').disabled = saving || editing || index < 0 || index >= picture.length - 1;
    byId('wbD1Adjust').disabled = saving || editing || !clip || unavailable.has(clip.asset_id);
  }
  function moveD1Selection(direction) {
    var picture = tracks[0] && tracks[0].clips || [];
    var index = picture.findIndex(function (clip) { return clip.clip_id === clipSelection; });
    var target = index + direction;
    if (index < 0 || target < 0 || target >= picture.length) return;
    selectTimelineClip(picture[target].clip_id);
  }
  async function openClipEditor(id, assetID, duplicate) {
    if (saving || editing) return;
    var found = id ? findClip(id) : null;
    if (id && !found) return;
    var epoch = draftEpoch, lifecycle = generation, body = showDialog(duplicate ? '复制片段' : found ? '调整片段' : '添加片段');
    var ownDialog = dialog, asset, existing = found && structuredClone(found.clip);
    body.append(element('p', 'wb-muted', '正在校验素材…'));
    try { asset = await verifiedAsset(assetID || existing.asset_id); }
    catch (error) { if (dialog === ownDialog) { body.replaceChildren(element('p', 'wb-error-text', message(error))); } return; }
    if (dialog !== ownDialog || epoch !== draftEpoch || lifecycle !== generation) return;
    if (schemaVersion() === 1 && asset.kind !== 'video') { body.replaceChildren(element('p', 'wb-error-text', '请先另存新版工程。')); return; }
    body.replaceChildren();
    body.append(element('p', 'wb-muted', LABELS[asset.kind] + (asset.kind === 'image' ? '' : ' · 原始时长 ' + seconds(asset.metadata.duration_us) + ' 秒')));
    var fields = element('div', 'wb-range-fields');
    function field(label, id, value) {
      var wrapper = element('label', 'wb-range-field', label), input = element('input');
      input.id = id; input.type = 'text'; input.inputMode = 'decimal'; input.value = value; input.autocomplete = 'off';
      wrapper.append(input); fields.append(wrapper); return input;
    }
    var sourceIn, sourceOut, stillDuration, position, gain, muted, splitAt;
    if (asset.kind === 'image') stillDuration = field('图片时长（秒）', 'wbClipDuration', seconds(existing ? existing.duration_us : 3000000));
    else {
      sourceIn = field('源起点（秒）', 'wbClipIn', seconds(existing ? existing.source_in_us : 0));
      sourceOut = field('源终点（秒）', 'wbClipOut', seconds(existing ? existing.source_out_us : Math.min(asset.metadata.duration_us, 120000000)));
    }
    if (asset.kind === 'audio') {
      var audioEnd = Math.max(0, ...tracks[1].clips.map(function (clip) { return clip.timeline_start_us + clip.duration_us; }));
      position = field('轨道起点（秒）', 'wbClipPosition', seconds(existing && !duplicate ? existing.timeline_start_us : audioEnd));
    }
    var audio = audioSettings(asset);
    if (schemaVersion() === 2 && audio) {
      gain = field('音量（1000 = 原音量）', 'wbClipGain', String(existing ? existing.audio.gain_milli : 1000));
      gain.type = 'number'; gain.min = '0'; gain.max = '2000'; gain.step = '1';
      var muteLabel = element('label', 'wb-mute-label');
      muted = element('input'); muted.type = 'checkbox'; muted.id = 'wbClipMuted'; muted.checked = !!(existing && existing.audio.muted);
      muteLabel.append(muted, element('span', '', '静音')); fields.append(muteLabel);
    }
    if (existing && !duplicate) splitAt = field('分割点（源秒数）', 'wbClipSplitAt', seconds(existing.source_in_us + Math.floor(existing.duration_us / 2)));
    body.append(fields);
    var status = element('p', 'wb-error-text'); status.setAttribute('role', 'status'); body.append(status);
    var commands = element('div', 'wb-timeline-actions');
    var apply = button(duplicate ? '确认复制' : found ? '应用区间' : '添加到轨道', function () { submit(false); }, 'wb-primary');
    apply.id = 'wbClipApply'; commands.append(apply);
    var split;
    if (splitAt) {
      split = button('分割', function () { submit(true); }); split.id = 'wbClipSplit'; commands.append(split);
    }
    body.append(commands);
    async function submit(splitting) {
      if (apply.disabled) return;
      if (epoch !== draftEpoch || lifecycle !== generation) { status.textContent = '草稿已变化，请重新打开片段。'; return; }
      try {
        var start = sourceIn ? microseconds(sourceIn.value) : 0;
        var end = sourceOut ? microseconds(sourceOut.value) : microseconds(stillDuration.value);
        var item = {
          clip_id: existing && !duplicate ? existing.clip_id : clipID(), asset_id: asset.asset_id,
          source_in_us: start, source_out_us: end, duration_us: end - start,
          timeline_start_us: position ? microseconds(position.value) : 0, playback_rate: { num: 1, den: 1 }
        };
        if (schemaVersion() === 2) {
          item.audio = null;
          if (gain) {
            if (!/^(?:0|[1-9][0-9]*)$/.test(gain.value)) throw new Error('音量需为 0–2000 的整数。');
            item.audio = { muted: muted.checked, gain_milli: Number(gain.value) };
          }
        }
        var cut = splitting ? microseconds(splitAt.value) : null;
        if (splitting && (cut <= start || cut >= end)) throw new Error('分割点需位于源区间内部。');
        apply.disabled = true; if (split) split.disabled = true;
        var ok = await commitTimeline(function (next, nextRefs) {
          if (!nextRefs.some(function (ref) { return ref.asset_id === asset.asset_id; })) nextRefs.push({ asset_id: asset.asset_id, kind: asset.kind, digest: asset.content_sha256 });
          var target = asset.kind === 'audio' ? next[1] : next[0], items = [item];
          if (splitting) {
            var right = structuredClone(item); right.clip_id = clipID(); right.source_in_us = cut;
            right.duration_us = end - cut; right.timeline_start_us = item.timeline_start_us + cut - start;
            if (asset.kind === 'image') { right.source_in_us = 0; right.source_out_us = right.duration_us; }
            item.source_out_us = cut; item.duration_us = cut - start; items.push(right);
          }
          if (existing && !duplicate) target.clips.splice(findClip(existing.clip_id, next).index, 1, ...items);
          else if (existing && target.kind === 'picture') target.clips.splice(findClip(existing.clip_id, next).index + 1, 0, ...items);
          else target.clips.push(...items);
        }, item.clip_id);
        if (dialog !== ownDialog) return;
        if (ok) closeDialog();
        else { status.textContent = byId('wbNotice').textContent; apply.disabled = false; if (split) split.disabled = false; }
      } catch (error) { status.textContent = error.code ? message(error) : error.message; apply.disabled = false; if (split) split.disabled = false; }
    }
    fields.addEventListener('keydown', function (event) { if (event.key === 'Enter') { event.preventDefault(); apply.click(); } });
    (sourceIn || stillDuration).focus();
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
    previewClip = null;
    if (previewAbort) previewAbort.abort();
    previewAbort = null;
    if (root) {
      resetPreviewView();
      var media = byId('wbPreview').querySelector('video, audio');
      if (media) { media.pause(); media.removeAttribute('src'); media.load(); }
      byId('wbPreview').replaceChildren();
      byId('wbPreviewActions').replaceChildren();
      byId('wbPreviewKind').textContent = '未选择素材';
      renderEmptyPreview();
      applyPreviewView();
    }
    if (previewURL) URL.revokeObjectURL(previewURL);
    previewURL = null;
  }
  function renderEmptyPreview() {
    var preview = byId('wbPreview');
    if (!preview) return;
    var empty = element('div', 'wb-empty');
    var symbol = element('span', 'wb-empty-symbol');
    symbol.setAttribute('aria-hidden', 'true');
    var actions = element('div', 'wb-empty-actions');
    var importButton = button('导入视频', function () { byId('wbFileInput').click(); }, 'wb-primary');
    var libraryButton = button('从图库选择', openLibrary);
    importButton.setAttribute('aria-label', '导入视频');
    libraryButton.setAttribute('aria-label', '从图库选择');
    actions.append(importButton, libraryButton);
    empty.append(symbol, element('p', '', '尚未选择素材'), actions);
    preview.replaceChildren(empty);
  }
  async function selectAsset(id, useProxy, selectedClipID) {
    clearPreview();
    var interval = selectedClipID && findClip(selectedClipID);
    clipSelection = interval ? selectedClipID : null;
    previewClip = interval ? structuredClone(interval.clip) : null;
    renderTimeline();
    var token = ++selection, controller = new AbortController(); previewAbort = controller;
    selected = null; renderAddState(); renderDetails();
    byId('wbPreviewKind').textContent = '正在加载';
    byId('wbPreview').replaceChildren(element('p', 'wb-preview-message', '正在读取素材…')); applyPreviewView();
    try {
      var asset = await json('/assets/' + id, { signal: controller.signal });
      if (!active || token !== selection) return;
      var reference = refs.find(function (ref) { return ref.asset_id === id; });
      if (reference && (reference.digest !== asset.content_sha256 || reference.kind !== asset.kind)) {
        unavailable.set(id, '素材内容已变化'); renderReferences(); throw failure('conflict');
      }
      selected = asset; unavailable.delete(id); renderAssets(); renderDetails(); renderAddState();
      byId('wbPreviewKind').textContent = previewClip ? '源片段 · ' + seconds(previewClip.source_in_us) + '–' + seconds(previewClip.source_out_us) + ' 秒' :
        asset.origin === 'derived' ? '导出成片' : LABELS[asset.kind];
      var path = '/assets/' + id + (useProxy ? '/proxy' : '/content');
      if (!previewClip && !useProxy && asset.kind === 'video' && (asset.byte_length > MAX_PREVIEW || asset.metadata.video_codec !== 'h264')) {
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
      byId('wbPreview').replaceChildren(element('p', 'wb-preview-message', message(error))); applyPreviewView();
      if (error.code === 'not_found' || error.code === 'conflict') {
        unavailable.set(id, error.code === 'conflict' ? '素材内容已变化' : '素材缺失');
        renderReferences();
        renderAddState();
      }
      if (selected && selected.kind === 'video' && !previewClip) proxyAction(selected);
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
    if (previewClip && asset.kind !== 'image') {
      var start = previewClip.source_in_us / 1000000, end = previewClip.source_out_us / 1000000;
      var initial = true, animation;
      function boundPlayback() {
        if (media.currentTime >= end) { media.pause(); if (media.currentTime > end) media.currentTime = end; }
        if (!media.paused && token === selection) animation = requestAnimationFrame(boundPlayback);
      }
      media.addEventListener('loadedmetadata', function () { if (initial) { initial = false; media.currentTime = start; } });
      media.addEventListener('seeking', function () {
        if (media.currentTime < start) media.currentTime = start;
        else if (media.currentTime > end) { media.pause(); media.currentTime = end; }
      });
      media.addEventListener('timeupdate', function () {
        if (media.currentTime >= end) { media.pause(); if (media.currentTime > end) media.currentTime = end; }
      });
      media.addEventListener('play', function () {
        if (media.currentTime >= end || media.currentTime < start) media.currentTime = start;
        cancelAnimationFrame(animation); animation = requestAnimationFrame(boundPlayback);
      });
      media.addEventListener('pause', function () { cancelAnimationFrame(animation); });
    }
    media.addEventListener('error', function () {
      if (token !== selection) return;
      byId('wbPreviewActions').replaceChildren(element('span', 'wb-error-text', '浏览器无法直接播放此素材。'));
      if (asset.kind === 'video') proxyAction(asset);
    });
    byId('wbPreview').replaceChildren(media); applyPreviewView();
    if (asset.kind === 'video' && !path.endsWith('/proxy') && !previewClip) proxyAction(asset);
  }
  async function displayThumbnail(asset, controller, token) {
    var blob = await boundedBlob(await request('/assets/' + asset.asset_id + '/thumbnail', { signal: controller.signal }), 4 * 1024 * 1024);
    if (!active || token !== selection) return;
    previewURL = URL.createObjectURL(blob);
    var img = element('img', 'wb-preview-media'); img.src = previewURL; img.alt = '视频缩略图';
    byId('wbPreview').replaceChildren(img); applyPreviewView(); proxyAction(asset);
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
    if (!selected) { details.append(element('p', 'wb-muted', '未选择素材')); renderA2Diagnostics(); return; }
    var metadata = selected.metadata, dl = element('dl', 'wb-metadata');
    var entries = [['类型', LABELS[selected.kind]], ['格式', metadata.format.toUpperCase()], ['大小', size(selected.byte_length)]];
    if (metadata.width) entries.push(['尺寸', metadata.width + ' × ' + metadata.height]);
    if (metadata.duration_us) entries.push(['时长', (metadata.duration_us / 1000000).toFixed(2) + ' 秒']);
    if (metadata.channels) entries.push(['声道', String(metadata.channels)]);
    entries.push(['来源', selected.origin === 'library' ? 'GenBox 图库' : selected.origin === 'derived' ? '本地导出' : '外部导入']);
    entries.forEach(function (entry) { dl.append(element('dt', '', entry[0]), element('dd', '', entry[1])); });
    details.append(dl);
    renderA2Diagnostics();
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
    rememberedExports = Array.from(jobs.keys()).filter(function (id) { return /^exp_[0-9a-f]{32}$/.test(id); }).slice(-12);
    remember('jobs', rememberedJobs);
    return remember('exports', rememberedExports);
  }
  function trackJob(result, names) {
    var previous = jobs.get(result.job.job_id);
    jobs.set(result.job.job_id, Object.assign({}, previous, result, {
      names: names || (previous && previous.names) || [], observation: ((previous && previous.observation) || 0) + 1
    }));
    var persisted = persistJobs(); renderJobs(); schedulePoll();
    return persisted;
  }
  function jobPath(job) { return (job.operation === 'export' ? '/exports/' : '/jobs/') + job.job_id; }
  async function publishExport(id) {
    var entry = jobs.get(id);
    if (!entry || entry.job.state !== 'succeeded' || entry.publishing || entry.receipt) return;
    entry.publishing = true; entry.publishError = ''; renderJobs();
    try {
      var receipt = await json('/exports/' + id + '/publish', { method: 'POST', json: {} });
      if (!exactKeys(receipt, ['job_id', 'asset_id', 'library_item_id']) || receipt.job_id !== id ||
          receipt.asset_id !== entry.job.asset_ids[0] || receipt.library_item_id !== 'genbox_' + id.slice(4)) throw failure('network');
      entry = jobs.get(id);
      if (entry) { entry.receipt = receipt; entry.publishUncertain = false; }
      await loadAssets(false);
      announce('成片已存入 GenBox 图库。');
    } catch (error) {
      entry = jobs.get(id);
      if (entry) {
        entry.publishUncertain = !(error.status >= 400 && error.status < 500);
        entry.publishError = entry.publishUncertain ? '入库结果尚未确认，请确认原任务的入库结果。' : message(error);
      }
    } finally {
      entry = jobs.get(id);
      if (entry) entry.publishing = false;
      renderJobs();
    }
  }
  function renderJobs() {
    var list = byId('wbJobList'); list.replaceChildren();
    byId('wbJobCount').textContent = String(jobs.size);
    renderA2Diagnostics();
    if (!taskCenterAutoOpened && jobs.size) { byId('wbTaskCenter').open = true; taskCenterAutoOpened = true; }
    if (!jobs.size) { list.append(element('p', 'wb-muted', '暂无任务')); return; }
    Array.from(jobs.values()).reverse().forEach(function (entry) {
      var job = entry.job, row = element('div', 'wb-job');
      row.dataset.jobId = job.job_id; row.dataset.state = job.state;
      var label = element('div', 'wb-job-heading');
      label.append(element('strong', '', LABELS[job.operation] || '本地任务'));
      var elapsed = Math.max(0, Math.floor(((TERMINAL.has(job.state) ? Date.parse(job.updated_at) : Date.now()) - Date.parse(job.created_at)) / 1000));
      label.append(element('span', 'wb-muted', (LABELS[job.state] || job.state) + ' · ' + (LABELS[job.stage] || job.stage) + (Number.isFinite(elapsed) ? ' · ' + elapsed + ' 秒' : '')));
      if (entry.error) label.append(element('span', 'wb-error-text', message(entry.error)));
      row.append(label);
      if (!TERMINAL.has(job.state) && !entry.missing) {
        var cancel = button('取消', async function () {
          if (entry.cancelling || job.state === 'cancel_requested') return;
          entry.cancelling = true; cancel.disabled = true;
          try {
            var options = job.operation === 'export' ? { method: 'POST', json: {} } : { method: 'POST' };
            var result = await json(jobPath(job) + '/cancel', options);
            trackJob(job.operation === 'export' ? exportEnvelope(result, job.job_id) : result);
          } catch (error) { report(error.code ? error : failure('network')); }
          finally {
            var latest = jobs.get(job.job_id);
            if (latest) latest.cancelling = false;
            renderJobs();
          }
        });
        cancel.disabled = !!entry.cancelling || job.state === 'cancel_requested';
        row.append(cancel);
      }
      if (job.operation === 'export' && job.state === 'succeeded' && !entry.missing) {
        var actions = element('div', 'wb-export-actions');
        actions.append(button('预览成片', function () {
          switchPanel('preview'); selectAsset(job.asset_ids[0]);
          byId('wbPreview').scrollIntoView({ block: 'center' });
        }));
        var publish = button(entry.receipt ? '已存入图库' : entry.publishUncertain ? '确认入库结果' : '存入图库', function () { publishExport(job.job_id); });
        publish.disabled = !!entry.publishing || !!entry.receipt;
        actions.append(publish); row.append(actions);
        if (entry.receipt) row.append(element('span', 'wb-export-receipt', '已存入图库 · ' + entry.receipt.library_item_id));
        if (entry.publishError) row.append(element('span', 'wb-file-result wb-error-text', entry.publishError));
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
        var observation = entry.observation;
        var result = await json(jobPath(entry.job));
        if (!active || epoch !== generation) return;
        if (!jobs.has(id) || jobs.get(id).observation !== observation) continue;
        if (entry.job.operation === 'export') result = exportEnvelope(result, id);
        jobs.set(id, Object.assign({}, jobs.get(id), result));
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
      rememberedExports.forEach(function (id) {
        if (!jobs.has(id)) jobs.set(id, { job: { job_id: id, operation: 'export', state: 'preparing', stage: 'lookup' }, names: [] });
      });
      renderExportState();
      aiSync(); aiDiscover(); aiRefreshTasks();
      if (project && !ai.instruction && !ai.dirty) aiRestore(false);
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
    if (!mounted) return;
    active = false; generation++; listing++; selection++;
    aiInvalidate();
    clearTimeout(ai.taskTimer); ai.taskRead++;
    aiStopReads();
    clearTimeout(timer); closeDialog(); clearPreview();
  }
  window.addEventListener('pagehide', function () { if (mounted) leave(); });
  window.addEventListener('genbox-authenticated', function () { if (active) connect(); });
  window.genboxWorkbench = { enter: enter, leave: leave };
})();
