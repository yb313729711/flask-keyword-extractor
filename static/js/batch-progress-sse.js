/**
 * 批处理进度可视化组件 - SSE版本
 * 使用Server-Sent Events实现实时进度推送，避免前端轮询
 */

class BatchProgressVisualizerSSE {
    constructor(containerId, options = {}) {
        this.container = document.getElementById(containerId);
        if (!this.container) {
            console.error(`[BatchProgressVisualizerSSE] 找不到容器: ${containerId}`);
            return;
        }
        this.batchId = null;
        this.eventSource = null;
        this.onProgressUpdate = options.onProgressUpdate || null;
        this.onComplete = options.onComplete || null;
        this.onError = options.onError || null;

        console.log(`[BatchProgressVisualizerSSE] 初始化组件, 容器: ${containerId}`);
        this.init();
    }

    init() {
        // 创建UI结构
        this.container.innerHTML = `
            <div class="batch-progress-container">
                <!-- 进度条区域 -->
                <div class="progress-section">
                    <h3>批处理进度 (SSE实时推送)</h3>
                    <div class="progress-bar-wrapper">
                        <div class="progress-info">
                            <span id="bp-processed">0</span> / <span id="bp-total">0</span>
                            <span class="progress-percent" id="bp-percent">0%</span>
                        </div>
                        <div class="progress-bar">
                            <div class="progress-fill" id="bp-fill"></div>
                        </div>
                        <div class="progress-stats">
                            <span class="stat-success">✓ 成功: <b id="bp-success">0</b></span>
                            <span class="stat-failed">✗ 失败: <b id="bp-failed">0</b></span>
                            <span class="stat-speed">⚡ 速度: <b id="bp-speed">0</b> 条/秒</span>
                            <span class="stat-eta">⏱ 预计剩余: <b id="bp-eta">--:--</b></span>
                        </div>
                    </div>
                </div>

                <!-- API状态网格 -->
                <div class="api-status-section">
                    <h3>API调用状态 (<span id="api-key-count">--</span>个KEY)</h3>
                    <div class="api-stats-summary">
                        <span>总调用: <b id="api-total-calls">0</b></span>
                        <span>成功率: <b id="api-success-rate">0%</b></span>
                        <span>活跃KEY: <b id="api-active-keys">0</b></span>
                    </div>
                    <div class="api-grid" id="api-grid">
                        <!-- API KEY状态块将在这里动态生成 -->
                    </div>
                    <div class="api-legend">
                        <span class="legend-item"><span class="legend-color legend-idle"></span>空闲</span>
                        <span class="legend-item"><span class="legend-color legend-active"></span>使用中</span>
                        <span class="legend-item"><span class="legend-color legend-success"></span>成功</span>
                        <span class="legend-item"><span class="legend-color legend-error"></span>失败</span>
                    </div>
                </div>

                <!-- 控制按钮 -->
                <div class="control-section">
                    <button id="btn-pause" class="btn btn-warning">⏸ 暂停</button>
                    <button id="btn-resume" class="btn btn-success" style="display:none;">▶ 继续</button>
                    <button id="btn-download" class="btn btn-primary" disabled>💾 下载结果</button>
                    <button id="btn-close" class="btn btn-secondary">✖ 关闭</button>
                </div>

                <!-- SSE状态指示器 -->
                <div class="sse-status" id="sse-status">
                    <span class="status-indicator" id="sse-indicator"></span>
                    <span class="status-text" id="sse-status-text">未连接</span>
                </div>
            </div>
        `;

        // 初始化API网格
        this.initAPIGrid();

        // 绑定按钮事件
        this.bindEvents();
    }

    initAPIGrid(keyCount = 32) {
        const grid = document.getElementById('api-grid');
        grid.innerHTML = '';

        // 动态创建KEY的状态块
        for (let i = 0; i < keyCount; i++) {
            const cell = document.createElement('div');
            cell.className = 'api-cell idle';
            cell.id = `api-cell-${i}`;
            cell.innerHTML = `
                <span class="cell-index">${i + 1}</span>
                <span class="cell-calls">0</span>
            `;
            grid.appendChild(cell);
        }
    }

    bindEvents() {
        document.getElementById('btn-pause').addEventListener('click', () => this.pause());
        document.getElementById('btn-resume').addEventListener('click', () => this.resume());
        document.getElementById('btn-download').addEventListener('click', () => this.download());
        document.getElementById('btn-close').addEventListener('click', () => this.close());
    }

    startMonitoring(batchId) {
        this.batchId = batchId;

        // 关闭旧的连接
        this.stopMonitoring();

        console.log(`[BatchProgressVisualizerSSE] 开始监控: ${batchId}`);

        // 创建SSE连接
        const url = `/api/batch_progress_sse/${batchId}`;
        console.log(`[BatchProgressVisualizerSSE] 连接到: ${url}`);

        this.eventSource = new EventSource(url);

        // 连接成功
        this.eventSource.addEventListener('connected', (event) => {
            console.log('[BatchProgressVisualizerSSE] SSE连接已建立');
            this.updateSSEStatus('connected', '已连接');
        });

        // 接收进度更新
        this.eventSource.addEventListener('progress', (event) => {
            try {
                const data = JSON.parse(event.data);
                console.log('[BatchProgressVisualizerSSE] 收到进度更新:', data);

                if (data.progress) {
                    this.updateProgress(data.progress);
                }

                if (data.api_stats) {
                    this.updateAPIStatus(data.api_stats);
                }

                // 回调函数
                if (this.onProgressUpdate) {
                    this.onProgressUpdate(data.progress, data.api_stats);
                }

            } catch (error) {
                console.error('[BatchProgressVisualizerSSE] 解析进度数据失败:', error);
            }
        });

        // 接收完成事件
        this.eventSource.addEventListener('complete', (event) => {
            try {
                const data = JSON.parse(event.data);
                console.log('[BatchProgressVisualizerSSE] 批处理完成:', data);

                if (data.progress) {
                    this.updateProgress(data.progress);
                }

                this.onComplete_(data.progress);

                // 完成后自动关闭连接
                setTimeout(() => {
                    this.stopMonitoring();
                }, 5000);  // 5秒后关闭连接

            } catch (error) {
                console.error('[BatchProgressVisualizerSSE] 解析完成数据失败:', error);
            }
        });

        // 心跳事件
        this.eventSource.addEventListener('heartbeat', (event) => {
            console.log('[BatchProgressVisualizerSSE] 收到心跳');
            this.updateSSEStatus('connected', '已连接 (接收中)');
        });

        // 错误处理
        this.eventSource.onerror = (error) => {
            console.error('[BatchProgressVisualizerSSE] SSE错误:', error);

            this.updateSSEStatus('error', '连接错误');

            if (this.onError) {
                this.onError('SSE连接错误');
            }

            // EventSource会自动尝试重连，这里不需要手动处理
        };

        this.updateSSEStatus('connecting', '连接中...');
    }

    stopMonitoring() {
        if (this.eventSource) {
            console.log('[BatchProgressVisualizerSSE] 关闭SSE连接');
            this.eventSource.close();
            this.eventSource = null;
        }
        this.updateSSEStatus('disconnected', '未连接');
    }

    updateSSEStatus(status, text) {
        const indicator = document.getElementById('sse-indicator');
        const statusText = document.getElementById('sse-status-text');

        if (!indicator || !statusText) return;

        // 移除所有状态类
        indicator.classList.remove('connecting', 'connected', 'error', 'disconnected');
        indicator.classList.add(status);

        statusText.textContent = text;

        // 根据状态设置颜色
        const colors = {
            'connecting': '#ffa500',
            'connected': '#4caf50',
            'error': '#f44336',
            'disconnected': '#999'
        };

        indicator.style.backgroundColor = colors[status] || '#999';
    }

    updateProgress(progress) {
        console.log('[BatchProgressVisualizerSSE] 更新进度显示:', progress);

        // 更新进度条
        const percent = progress.progress_percent || 0;

        const processedEl = document.getElementById('bp-processed');
        const totalEl = document.getElementById('bp-total');
        const percentEl = document.getElementById('bp-percent');
        const fillEl = document.getElementById('bp-fill');

        if (!processedEl || !totalEl || !percentEl || !fillEl) {
            console.error('[BatchProgressVisualizerSSE] 找不到进度条元素!');
            return;
        }

        processedEl.textContent = progress.processed_count;
        totalEl.textContent = progress.total_count;
        percentEl.textContent = percent.toFixed(1) + '%';
        fillEl.style.width = percent + '%';

        // 更新统计
        const successEl = document.getElementById('bp-success');
        const failedEl = document.getElementById('bp-failed');
        const speedEl = document.getElementById('bp-speed');
        const etaEl = document.getElementById('bp-eta');

        if (successEl && failedEl) {
            successEl.textContent = progress.success_count || 0;
            failedEl.textContent = progress.failed_count || 0;
        }

        if (speedEl) {
            speedEl.textContent = (progress.speed || 0).toFixed(2);
        }

        if (etaEl) {
            if (progress.eta_seconds && progress.eta_seconds > 0) {
                const minutes = Math.floor(progress.eta_seconds / 60);
                const seconds = progress.eta_seconds % 60;
                etaEl.textContent = `${minutes}:${seconds.toString().padStart(2, '0')}`;
            } else {
                etaEl.textContent = '--:--';
            }
        }
    }

    updateAPIStatus(statistics) {
        console.log('[BatchProgressVisualizerSSE] 更新API状态:', statistics);

        // 首次更新时，根据实际KEY数量重新初始化网格
        const keyCountEl = document.getElementById('api-key-count');
        if (keyCountEl && statistics.key_stats && Array.isArray(statistics.key_stats) && statistics.key_stats.length > 0) {
            const actualKeyCount = statistics.key_stats.length;
            keyCountEl.textContent = actualKeyCount;

            // 如果网格中的KEY数量与实际不符，重新初始化
            const grid = document.getElementById('api-grid');
            const existingCells = grid.querySelectorAll('.api-cell');
            if (existingCells.length !== actualKeyCount) {
                console.log(`[BatchProgressVisualizerSSE] 重新初始化API网格: ${existingCells.length} -> ${actualKeyCount}`);
                this.initAPIGrid(actualKeyCount);
            }
        }

        // 更新统计摘要
        const totalCallsEl = document.getElementById('api-total-calls');
        const successRateEl = document.getElementById('api-success-rate');
        const activeKeysEl = document.getElementById('api-active-keys');

        if (totalCallsEl) {
            totalCallsEl.textContent = statistics.total_calls || 0;
        }

        if (successRateEl) {
            const rate = statistics.total_calls > 0
                ? ((statistics.successful_calls / statistics.total_calls) * 100).toFixed(1)
                : 0;
            successRateEl.textContent = rate + '%';
        }

        if (activeKeysEl) {
            activeKeysEl.textContent = statistics.active_keys || 0;
        }

        // 更新网格状态
        if (statistics.key_stats && Array.isArray(statistics.key_stats)) {
            statistics.key_stats.forEach((keyStat, index) => {
                const cell = document.getElementById(`api-cell-${index}`);
                if (!cell) return;

                // 移除所有状态类
                cell.classList.remove('idle', 'active', 'success', 'error');

                // 添加新的状态类
                if (keyStat.status === 'idle') {
                    cell.classList.add('idle');
                } else if (keyStat.status === 'active') {
                    cell.classList.add('active');
                } else if (keyStat.status === 'success' || keyStat.calls > 0) {
                    cell.classList.add('success');
                } else if (keyStat.status === 'error') {
                    cell.classList.add('error');
                }

                // 更新调用次数
                const callsEl = cell.querySelector('.cell-calls');
                if (callsEl) {
                    callsEl.textContent = keyStat.calls || 0;
                }
            });
        }
    }

    onComplete_(progress) {
        console.log('[BatchProgressVisualizerSSE] 批处理完成');

        // 启用下载按钮，隐藏暂停按钮
        const downloadBtn = document.getElementById('btn-download');
        const pauseBtn = document.getElementById('btn-pause');
        if (downloadBtn) {
            downloadBtn.disabled = false;
        }
        if (pauseBtn) {
            pauseBtn.style.display = 'none';
        }

        // 回调函数
        if (this.onComplete) {
            this.onComplete(progress);
        }
    }

    async pause() {
        if (!this.batchId) return;

        try {
            const res = await fetch(`/api/batch_pause/${this.batchId}`, {
                method: 'POST'
            });
            const data = await res.json();

            if (data.success) {
                const pauseBtn = document.getElementById('btn-pause');
                const resumeBtn = document.getElementById('btn-resume');

                if (pauseBtn) pauseBtn.style.display = 'none';
                if (resumeBtn) resumeBtn.style.display = 'inline-block';

                console.log('[BatchProgressVisualizerSSE] 批处理已暂停');
            } else {
                console.error('[BatchProgressVisualizerSSE] 暂停失败:', data.error);
            }
        } catch (error) {
            console.error('[BatchProgressVisualizerSSE] 暂停失败:', error);
        }
    }

    async resume() {
        if (!this.batchId) return;

        try {
            const res = await fetch(`/api/batch_resume/${this.batchId}`, {
                method: 'POST'
            });
            const data = await res.json();

            if (data.success) {
                const pauseBtn = document.getElementById('btn-pause');
                const resumeBtn = document.getElementById('btn-resume');

                if (resumeBtn) resumeBtn.style.display = 'none';
                if (pauseBtn) pauseBtn.style.display = 'inline-block';

                console.log('[BatchProgressVisualizerSSE] 批处理已继续');
            } else {
                console.error('[BatchProgressVisualizerSSE] 继续失败:', data.error);
            }
        } catch (error) {
            console.error('[BatchProgressVisualizerSSE] 继续失败:', error);
        }
    }

    download() {
        if (!this.batchId) return;
        window.location.href = `/api/download_batch_result/${this.batchId}`;
    }

    close() {
        this.stopMonitoring();

        // 移除UI
        if (this.container) {
            this.container.innerHTML = '';
        }

        console.log('[BatchProgressVisualizerSSE] 组件已关闭');
    }
}

// 导出到全局
window.BatchProgressVisualizerSSE = BatchProgressVisualizerSSE;
