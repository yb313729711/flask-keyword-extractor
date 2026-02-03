/**
 * 批处理进度可视化组件
 * 包含：进度条、统计信息、API状态网格
 */

class BatchProgressVisualizer {
    constructor(containerId, options = {}) {
        this.container = document.getElementById(containerId);
        if (!this.container) {
            console.error(`[BatchProgressVisualizer] 找不到容器: ${containerId}`);
            return;
        }
        this.batchId = null;
        this.pollInterval = options.pollInterval || 2000;  // 默认2秒
        this.intervalId = null;
        this.onProgressUpdate = options.onProgressUpdate || null;
        this.onComplete = options.onComplete || null;
        this.onError = options.onError || null;

        console.log(`[BatchProgressVisualizer] 初始化组件, 容器: ${containerId}`);
        this.init();
    }

    init() {
        // 创建UI结构
        this.container.innerHTML = `
            <div class="batch-progress-container">
                <!-- 进度条区域 -->
                <div class="progress-section">
                    <h3>批处理进度</h3>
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
                    <h3>API调用状态 (32个KEY)</h3>
                    <div class="api-stats-summary">
                        <span>总调用: <b id="api-total-calls">0</b></span>
                        <span>成功率: <b id="api-success-rate">0%</b></span>
                        <span>活跃KEY: <b id="api-active-keys">0</b></span>
                    </div>
                    <div class="api-grid" id="api-grid">
                        <!-- 32个API KEY状态块将在这里动态生成 -->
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
            </div>
        `;

        // 初始化API网格
        this.initAPIGrid();

        // 绑定按钮事件
        this.bindEvents();
    }

    initAPIGrid() {
        const grid = document.getElementById('api-grid');
        grid.innerHTML = '';

        // 创建32个KEY的状态块
        for (let i = 0; i < 32; i++) {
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

        // 立即查询一次
        this.update();

        // 开始轮询
        this.intervalId = setInterval(() => {
            this.update();
        }, this.pollInterval);
    }

    stopMonitoring() {
        if (this.intervalId) {
            clearInterval(this.intervalId);
            this.intervalId = null;
        }
    }

    async update() {
        if (!this.batchId) return;

        try {
            console.log(`[BatchProgressVisualizer] 查询进度: ${this.batchId}`);

            // 同时查询进度和API状态
            const [progressRes, apiRes] = await Promise.all([
                fetch(`/api/batch_progress/${this.batchId}`),
                fetch(`/api/api_statistics`)
            ]);

            const progressData = await progressRes.json();
            const apiData = await apiRes.json();

            console.log('[BatchProgressVisualizer] 进度数据:', progressData);
            console.log('[BatchProgressVisualizer] API数据:', apiData);

            if (progressData.success) {
                this.updateProgress(progressData.progress);
            } else {
                console.error('[BatchProgressVisualizer] 进度数据返回失败:', progressData);
            }

            if (apiData.success) {
                this.updateAPIStatus(apiData.statistics);
            } else {
                console.error('[BatchProgressVisualizer] API数据返回失败:', apiData);
            }

            // 回调函数
            if (this.onProgressUpdate) {
                this.onProgressUpdate(progressData.progress, apiData.statistics);
            }

            // 检查是否完成
            if (progressData.progress && progressData.progress.status === 'completed') {
                this.onComplete_(progressData.progress);
            }

        } catch (error) {
            console.error('[BatchProgressVisualizer] 更新进度失败:', error);
            if (this.onError) {
                this.onError(error.message);
            }
        }
    }

    updateProgress(progress) {
        console.log('[BatchProgressVisualizer] 更新进度显示:', progress);

        // 更新进度条
        const percent = progress.progress_percent || 0;

        const processedEl = document.getElementById('bp-processed');
        const totalEl = document.getElementById('bp-total');
        const percentEl = document.getElementById('bp-percent');
        const fillEl = document.getElementById('bp-fill');

        if (!processedEl || !totalEl || !percentEl || !fillEl) {
            console.error('[BatchProgressVisualizer] 找不到进度条元素!');
            return;
        }

        processedEl.textContent = progress.processed_count;
        totalEl.textContent = progress.total_count;
        percentEl.textContent = percent.toFixed(1) + '%';
        fillEl.style.width = percent + '%';

        // 更新统计
        const successEl = document.getElementById('bp-success');
        const failedEl = document.getElementById('bp-failed');

        if (successEl && failedEl) {
            successEl.textContent = progress.success_count;
            failedEl.textContent = progress.failed_count;
        }

        // 更新速度
        if (progress.speed !== undefined) {
            const speedEl = document.getElementById('bp-speed');
            if (speedEl) {
                speedEl.textContent = progress.speed.toFixed(2);
            }
        }

        // 更新ETA
        if (progress.eta_seconds) {
            const eta = this.formatTime(progress.eta_seconds);
            const etaEl = document.getElementById('bp-eta');
            if (etaEl) {
                etaEl.textContent = eta;
            }
        }

        // 更新状态
        if (progress.status === 'completed') {
            const downloadBtn = document.getElementById('btn-download');
            const pauseBtn = document.getElementById('btn-pause');
            if (downloadBtn) downloadBtn.disabled = false;
            if (pauseBtn) pauseBtn.style.display = 'none';
        }
    }

    updateAPIStatus(stats) {
        console.log('[BatchProgressVisualizer] 更新API状态:', stats);

        // 更新汇总
        const totalCallsEl = document.getElementById('api-total-calls');
        const successRateEl = document.getElementById('api-success-rate');
        const activeKeysEl = document.getElementById('api-active-keys');

        if (!totalCallsEl || !successRateEl || !activeKeysEl) {
            console.error('[BatchProgressVisualizer] 找不到API汇总元素!');
            return;
        }

        totalCallsEl.textContent = stats.total_calls;
        successRateEl.textContent = stats.success_rate.toFixed(1) + '%';

        const activeCount = stats.keys_status.filter(k => k.is_using).length;
        activeKeysEl.textContent = activeCount;

        // 更新每个KEY的状态
        if (!stats.keys_status || stats.keys_status.length === 0) {
            console.warn('[BatchProgressVisualizer] keys_status为空');
            return;
        }

        stats.keys_status.forEach((keyStatus, index) => {
            const cell = document.getElementById(`api-cell-${index}`);
            if (!cell) {
                console.warn(`[BatchProgressVisualizer] 找不到API单元格: api-cell-${index}`);
                return;
            }

            // 移除所有状态类
            cell.classList.remove('idle', 'active', 'success', 'error');

            // 根据状态添加类
            if (keyStatus.is_using) {
                cell.classList.add('active');
            } else if (keyStatus.call_count > 0 && keyStatus.fail_count === 0) {
                cell.classList.add('success');
            } else if (keyStatus.fail_count > 0) {
                cell.classList.add('error');
            } else {
                cell.classList.add('idle');
            }

            // 更新调用次数
            const callsEl = cell.querySelector('.cell-calls');
            if (callsEl) {
                callsEl.textContent = keyStatus.call_count;
            }

            // 添加成功率提示
            const successRate = keyStatus.success_rate;
            const callCount = keyStatus.call_count;
            cell.title = `KEY ${index + 1}: ${callCount}次调用, ${successRate.toFixed(1)}%成功率`;
        });
    }

    formatTime(seconds) {
        const hours = Math.floor(seconds / 3600);
        const minutes = Math.floor((seconds % 3600) / 60);
        const secs = seconds % 60;

        if (hours > 0) {
            return `${hours}:${minutes.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
        } else {
            return `${minutes}:${secs.toString().padStart(2, '0')}`;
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
                this.stopMonitoring();
                document.getElementById('btn-pause').style.display = 'none';
                document.getElementById('btn-resume').style.display = 'inline-block';
                showToast('批处理已暂停', 'info');
            }
        } catch (error) {
            console.error('暂停失败:', error);
            showToast('暂停失败', 'error');
        }
    }

    async resume() {
        if (!this.batchId) return;

        // 这里需要前端实现恢复逻辑
        // 可以重新调用batch_extract_safe API，传入resume_batch_id
        showToast('继续功能需要结合后端实现', 'info');
    }

    download() {
        if (!this.batchId) return;
        window.location.href = `/api/download_batch_result/${this.batchId}`;
    }

    close() {
        this.stopMonitoring();
        if (this.container) {
            this.container.innerHTML = '';
        }
    }

    onComplete_(progressData) {
        this.stopMonitoring();
        document.getElementById('btn-download').disabled = false;
        document.getElementById('btn-pause').style.display = 'none';

        if (this.onComplete) {
            this.onComplete(progressData);
        }

        showToast('批处理完成！', 'success');
    }
}
