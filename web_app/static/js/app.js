// 全局状态
let currentResult = null;
let currentSegments = [];
let activeSegmentIndex = null;
let allKeywords = [];  // 存储所有提取的关键词（扁平化列表）

// DOM加载完成后初始化
document.addEventListener('DOMContentLoaded', function() {
    initTabs();
    initEventListeners();
    loadStatistics();
});

// 初始化标签切换
function initTabs() {
    const tabBtns = document.querySelectorAll('.tab-btn');
    const tabContents = document.querySelectorAll('.tab-content');

    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const tabName = btn.getAttribute('data-tab');

            // 移除所有active类
            tabBtns.forEach(b => b.classList.remove('active'));
            tabContents.forEach(c => c.classList.remove('active'));

            // 添加active类到当前标签
            btn.classList.add('active');
            document.getElementById(`${tabName}-tab`).classList.add('active');

            // 如果切换到统计页,刷新统计数据
            if (tabName === 'statistics') {
                loadStatistics();
            }

            // 如果切换到回溯页,显示关键词列表
            if (tabName === 'traceback' && allKeywords.length > 0) {
                displayKeywordList();
            }
        });
    });
}

// 初始化事件监听
function initEventListeners() {
    // 提取关键词按钮
    document.getElementById('extract-btn').addEventListener('click', handleExtract);

    // 清空按钮
    document.getElementById('clear-btn').addEventListener('click', handleClear);

    // 对比按钮
    document.getElementById('compare-btn').addEventListener('click', handleCompare);

    // 刷新统计按钮
    document.getElementById('refresh-stats-btn').addEventListener('click', loadStatistics);

    // 导出按钮
    document.getElementById('export-btn').addEventListener('click', handleExport);

    // 关键词回溯按钮
    document.getElementById('traceback-btn').addEventListener('click', handleTraceback);
    document.getElementById('clear-traceback-btn').addEventListener('click', handleClearTraceback);

    // 数据类型切换监听
    document.querySelectorAll('input[name="data_type"]').forEach(radio => {
        radio.addEventListener('change', function() {
            const channelGroup = document.getElementById('channel-group');
            const channelInputs = channelGroup.querySelectorAll('input[type="radio"]');

            if (this.value === 'owner') {
                // 车主口碑：启用数据渠道选择
                channelInputs.forEach(input => {
                    input.disabled = false;
                });
                channelGroup.style.opacity = '1';
                channelGroup.style.pointerEvents = 'auto';
            } else {
                // 游客评论：禁用数据渠道选择（游客评论不需要选择渠道）
                channelInputs.forEach(input => {
                    input.disabled = true;
                });
                channelGroup.style.opacity = '0.5';
                channelGroup.style.pointerEvents = 'none';
            }
        });
    });
}

// 处理提取关键词
async function handleExtract() {
    const content = document.getElementById('content').value.trim();
    const dataType = document.querySelector('input[name="data_type"]:checked').value;
    const dataChannel = document.querySelector('input[name="data_channel"]:checked').value;

    if (!content) {
        showToast('请输入评论内容', 'error');
        return;
    }

    const btn = document.getElementById('extract-btn');
    const btnText = btn.querySelector('.btn-text');
    const originalText = btnText.textContent;

    setButtonLoading(btn, true);

    // 显示处理提示
    const segmentCount = (content.match(/[。；;]/g) || []).length + 1;
    showToast(`开始处理，共${segmentCount}个段落，使用并发模式加速...`, 'info');

    // 创建AbortController用于超时取消
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 180000); // 3分钟超时

    // 启动计时器
    const startTime = Date.now();
    let timerInterval = setInterval(() => {
        const elapsedSeconds = ((Date.now() - startTime) / 1000).toFixed(1);
        btnText.textContent = `处理中... ${elapsedSeconds}秒`;
    }, 100);

    try {
        const response = await fetch('/api/extract', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                content: content,
                data_type: dataType,
                data_channel: dataChannel,
                car_model_id: 1,
                data_source_id: 1,
                use_parallel: true  // 启用并发处理
            }),
            signal: controller.signal
        });

        clearTimeout(timeoutId);
        clearInterval(timerInterval);

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const result = await response.json();

        if (result.success) {
            const elapsedTime = ((Date.now() - startTime) / 1000).toFixed(1);

            currentResult = {
                content: content,
                data_type: dataType,
                segments: result.segments,
                comment_id: result.db_save_result?.comment_id
            };
            currentSegments = result.segments;
            activeSegmentIndex = null;

            // 扁平化存储所有关键词
            allKeywords = [];
            result.segments.forEach((segment, segIndex) => {
                segment.keywords.forEach((keyword, kwIndex) => {
                    allKeywords.push({
                        ...keyword,
                        segmentIndex: segIndex,
                        keywordIndex: kwIndex,
                        segmentText: segment.text
                    });
                });
            });

            displayResult(result);

            // 更新耗时显示
            const elapsedTimeElement = document.getElementById('extraction-elapsed-time');
            if (elapsedTimeElement) {
                elapsedTimeElement.textContent = elapsedTime;
            }

            // 统计成功/失败数量
            const successCount = result.segments.filter(s => s.extraction_success).length;
            const failCount = result.segments.length - successCount;

            // 显示处理结果
            let message = `提取成功！耗时${elapsedTime}秒，处理方式：${result.processing_method === 'parallel' ? '并发' : '串行'}`;

            // 显示过滤统计
            if (result.filter_stats) {
                message += `\n内容过滤：${result.filter_stats.original_count}段 → ${result.filter_stats.final_count}段`;
                if (result.filter_stats.filtered_count > 0) {
                    message += `（过滤${result.filter_stats.filtered_count}段无关内容）`;
                }
            }

            if (failCount > 0) {
                message += `\n提取结果：成功${successCount}个，失败${failCount}个`;
            }

            // 显示数据库保存状态
            if (result.db_save_result) {
                if (result.db_save_result.saved) {
                    message += `\n数据已保存到数据库 (ID: ${result.db_save_result.comment_id})`;
                    showToast(message, 'success');
                } else {
                    message += `\n数据库保存失败: ${result.db_save_result.error}`;
                    showToast(message, 'warning');
                }
            } else {
                showToast(message, 'success');
            }
        } else {
            showToast('提取失败: ' + result.error, 'error');
        }
    } catch (error) {
        // 处理超时错误
        if (error.name === 'AbortError') {
            showToast('请求超时（3分钟），请尝试减少文本长度或刷新重试', 'error');
        } else {
            showToast('请求失败: ' + error.message, 'error');
        }
    } finally {
        clearTimeout(timeoutId);
        clearInterval(timerInterval);
        btnText.textContent = originalText;
        setButtonLoading(btn, false);
    }
}

// 显示提取结果
function displayResult(result) {
    const resultSection = document.getElementById('result-section');
    const originalContent = document.getElementById('original-content');
    const segmentsList = document.getElementById('segments-list');
    const keywordsResult = document.getElementById('keywords-result');

    // 清理评论内容：移除\n字符
    const cleanContent = result.original_content.replace(/\\n/g, '');

    // 显示原始评论内容（不带高亮）
    originalContent.innerHTML = escapeHtml(cleanContent);

    // 显示段落列表
    if (result.segments.length === 0) {
        segmentsList.innerHTML = '<p class="no-result">未分段</p>';
    } else {
        let segmentsHtml = '';
        result.segments.forEach((segment, index) => {
            const isActive = index === activeSegmentIndex ? 'active' : '';
            // 清理段落文本：移除\n字符
            const cleanSegmentText = segment.text.replace(/\\n/g, '');
            segmentsHtml += `
                <div class="segment-item ${isActive}" data-index="${index}">
                    <div class="segment-text">${escapeHtml(cleanSegmentText)}</div>
                    <div class="segment-info">
                        <span class="segment-index">段落 ${index + 1}</span>
                        <span class="keyword-count">${segment.keywords.length} 个关键词</span>
                    </div>
                </div>
            `;
        });
        segmentsList.innerHTML = segmentsHtml;

        // 为每个段落添加点击事件
        document.querySelectorAll('.segment-item').forEach(item => {
            item.addEventListener('click', function() {
                const index = parseInt(this.getAttribute('data-index'));
                activateSegment(index);
            });
        });
    }

    // 如果有激活的段落，显示其关键词
    if (activeSegmentIndex !== null && activeSegmentIndex < result.segments.length) {
        displayKeywords(result.segments[activeSegmentIndex]);
    } else {
        keywordsResult.innerHTML = '<p class="hint-text">请点击左侧段落查看关键词</p>';
    }

    resultSection.style.display = 'block';
}

// 激活某个段落
function activateSegment(index) {
    const segments = currentSegments;

    // 移除之前的激活状态
    document.querySelectorAll('.segment-item').forEach(item => {
        item.classList.remove('active');
    });

    // 激活新的段落
    activeSegmentIndex = index;
    const segmentItems = document.querySelectorAll('.segment-item');
    if (segmentItems[index]) {
        segmentItems[index].classList.add('active');
    }

    // 在原始内容中高亮该段落
    highlightSegmentInOriginal(segments[index]);

    // 显示该段落的关键词
    displayKeywords(segments[index]);
}

// 在原始内容中高亮段落
function highlightSegmentInOriginal(segment) {
    const originalContent = document.getElementById('original-content');
    const fullContent = currentResult.content.replace(/\\n/g, '');  // 清理换行符

    // 构建高亮后的HTML
    const before = fullContent.substring(0, segment.start_index);
    const highlighted = fullContent.substring(segment.start_index, segment.end_index);
    const after = fullContent.substring(segment.end_index);

    // 清理高亮文本中的\n
    const cleanHighlighted = highlighted.replace(/\\n/g, '');

    originalContent.innerHTML =
        escapeHtml(before) +
        `<span class="highlight-segment">${escapeHtml(cleanHighlighted)}</span>` +
        escapeHtml(after);

    // 滚动到高亮位置
    const highlightElement = originalContent.querySelector('.highlight-segment');
    if (highlightElement) {
        highlightElement.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
}

// 显示关键词
function displayKeywords(segment) {
    const keywordsResult = document.getElementById('keywords-result');

    if (!segment.keywords || segment.keywords.length === 0) {
        keywordsResult.innerHTML = '<p class="no-result">该段落未提取到关键词</p>';
        return;
    }

    // 使用表格展示
    let html = '<table class="keywords-table">';
    html += `
        <thead>
            <tr>
                <th>序号</th>
                <th>对象</th>
                <th>属性</th>
                <th>评价</th>
                <th>正负面情绪</th>
                <th>验证</th>
            </tr>
        </thead>
        <tbody>
    `;

    segment.keywords.forEach((kw, index) => {
        html += `
            <tr>
                <td>${index + 1}</td>
                <td>${escapeHtml(kw['对象'])}</td>
                <td>${escapeHtml(kw['属性'])}</td>
                <td>${escapeHtml(kw['评价'])}</td>
                <td><span class="sentiment-badge ${kw['正负面情绪']}">${escapeHtml(kw['正负面情绪'])}</span></td>
                <td>
                    <button class="validate-btn btn-success" data-segment-index="${activeSegmentIndex}" data-keyword-index="${index}" data-valid="true">✓</button>
                    <button class="validate-btn btn-danger" data-segment-index="${activeSegmentIndex}" data-keyword-index="${index}" data-valid="false">✗</button>
                </td>
            </tr>
        `;
    });

    html += '</tbody></table>';
    keywordsResult.innerHTML = html;

    // 为验证按钮添加事件监听
    document.querySelectorAll('.validate-btn').forEach(btn => {
        btn.addEventListener('click', handleKeywordValidation);
    });
}

// 处理关键词级别验证
async function handleKeywordValidation() {
    const btn = this;
    const segmentIndex = parseInt(btn.getAttribute('data-segment-index'));
    const keywordIndex = parseInt(btn.getAttribute('data-keyword-index'));
    const isValid = btn.getAttribute('data-valid') === 'true';

    if (!currentResult) {
        showToast('没有可验证的结果', 'error');
        return;
    }

    // 检查是否有comment_id（说明数据已保存到数据库）
    const hasDatabaseRecord = currentResult.comment_id !== undefined;

    if (!hasDatabaseRecord) {
        // 如果没有数据库记录，只保存到文件
        const keyword = currentResult.segments[segmentIndex].keywords[keywordIndex];
        const validationData = {
            content: currentResult.content,
            data_type: currentResult.data_type,
            extracted_keywords: [keyword],
            is_correct: isValid
        };

        try {
            const response = await fetch('/api/validate', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(validationData)
            });

            const result = await response.json();

            if (result.success) {
                showToast(isValid ? '已标记为正确 ✓' : '已标记为错误 ✗', 'success');

                // 高亮显示被点击的按钮
                const row = btn.closest('tr');
                row.querySelectorAll('.validate-btn').forEach(b => {
                    b.style.opacity = '0.3';
                });
                btn.style.opacity = '1';
            } else {
                showToast('保存失败', 'error');
            }
        } catch (error) {
            showToast('请求失败: ' + error.message, 'error');
        }
    } else {
        // 有数据库记录，调用新的关键词验证API
        const validationData = {
            comment_id: currentResult.comment_id,
            segment_index: segmentIndex + 1,  // 数据库从1开始
            keyword_index: keywordIndex + 1,   // 数据库从1开始
            is_correct: isValid
        };

        try {
            const response = await fetch('/api/validate_keyword', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(validationData)
            });

            const result = await response.json();

            if (result.success) {
                showToast(isValid ? '已标记为正确 ✓（已保存到数据库）' : '已标记为错误 ✗（已保存到数据库）', 'success');

                // 高亮显示被点击的按钮
                const row = btn.closest('tr');
                row.querySelectorAll('.validate-btn').forEach(b => {
                    b.style.opacity = '0.3';
                });
                btn.style.opacity = '1';
            } else {
                showToast('保存失败: ' + result.error, 'error');
            }
        } catch (error) {
            showToast('请求失败: ' + error.message, 'error');
        }
    }
}

// 处理对比
async function handleCompare() {
    const content = document.getElementById('compare-content').value.trim();
    const dataType = document.querySelector('input[name="compare_data_type"]:checked').value;

    if (!content) {
        showToast('请输入评论内容', 'error');
        return;
    }

    const btn = document.getElementById('compare-btn');
    setButtonLoading(btn, true);

    try {
        const response = await fetch('/api/compare', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                content: content,
                data_type: dataType
            })
        });

        const result = await response.json();

        if (result.success) {
            displayComparison(result.comparisons);
            showToast('对比完成!', 'success');
        } else {
            showToast('对比失败: ' + result.error, 'error');
        }
    } catch (error) {
        showToast('请求失败: ' + error.message, 'error');
    } finally {
        setButtonLoading(btn, false);
    }
}

// 显示对比结果
function displayComparison(comparisons) {
    const resultSection = document.getElementById('compare-result-section');
    const resultContent = document.getElementById('compare-result-content');

    let html = '<div class="comparison-list">';

    comparisons.forEach((comp, index) => {
        const keywords = comp.result.keywords || [];
        html += `
            <div class="comparison-item">
                <h4>第 ${comp.attempt} 次提取</h4>
                <div class="comparison-content">
        `;

        if (keywords.length === 0) {
            html += '<p class="no-result">未提取到关键词</p>';
        } else {
            html += '<div class="keywords-table">';
            keywords.forEach((kw, kwIndex) => {
                html += `
                    <div class="keyword-row">
                        <span class="row-index">${kwIndex + 1}</span>
                        <span>${kw['对象']}</span>
                        <span>-</span>
                        <span>${kw['属性']}</span>
                        <span>-</span>
                        <span>${kw['评价']}</span>
                        <span>-</span>
                        <span class="sentiment ${kw['正负面情绪']}">${kw['正负面情绪']}</span>
                    </div>
                `;
            });
            html += '</div>';
        }

        html += `
                </div>
            </div>
        `;
    });

    html += '</div>';
    resultContent.innerHTML = html;
    resultSection.style.display = 'block';
}

// 加载统计数据
async function loadStatistics() {
    const btn = document.getElementById('refresh-stats-btn');
    setButtonLoading(btn, true);

    try {
        const response = await fetch('/api/statistics');
        const result = await response.json();

        if (result.success) {
            displayStatistics(result.statistics);
        } else {
            showToast('加载统计失败', 'error');
        }
    } catch (error) {
        showToast('请求失败: ' + error.message, 'error');
    } finally {
        setButtonLoading(btn, false);
    }
}

// 显示统计数据
function displayStatistics(stats) {
    // 更新概览卡片
    document.getElementById('total-count').textContent = stats.total;
    document.getElementById('correct-count').textContent = stats.correct;
    document.getElementById('incorrect-count').textContent = stats.incorrect;
    document.getElementById('accuracy-rate').textContent = stats.accuracy + '%';

    // 分类统计
    const byTypeStats = document.getElementById('by-type-stats');
    let byTypeHtml = '<div class="type-stats-grid">';

    for (const [type, data] of Object.entries(stats.by_type)) {
        const typeName = type === 'owner' ? '车主口碑' : '游客评论';
        byTypeHtml += `
            <div class="type-stat-card">
                <h4>${typeName}</h4>
                <div class="type-stat-row">
                    <span>总数:</span>
                    <span>${data.total}</span>
                </div>
                <div class="type-stat-row">
                    <span>正确:</span>
                    <span class="stat-success">${data.correct}</span>
                </div>
                <div class="type-stat-row">
                    <span>准确率:</span>
                    <span>${data.accuracy}%</span>
                </div>
            </div>
        `;
    }

    byTypeHtml += '</div>';
    byTypeStats.innerHTML = byTypeHtml || '<p class="no-result">暂无数据</p>';

    // 最近记录
    const recentResults = document.getElementById('recent-results');
    if (stats.recent_results.length === 0) {
        recentResults.innerHTML = '<p class="no-result">暂无验证记录</p>';
    } else {
        let recentHtml = '<div class="recent-results-list">';
        stats.recent_results.reverse().forEach((result, index) => {
            const statusClass = result.is_correct ? 'success' : 'error';
            const statusText = result.is_correct ? '✓ 正确' : '✗ 错误';
            const time = new Date(result.timestamp).toLocaleString('zh-CN');

            recentHtml += `
                <div class="recent-result-item">
                    <div class="result-header">
                        <span class="result-status ${statusClass}">${statusText}</span>
                        <span class="result-time">${time}</span>
                    </div>
                    <div class="result-content-preview">${escapeHtml(result.content.substring(0, 100))}${result.content.length > 100 ? '...' : ''}</div>
                </div>
            `;
        });
        recentHtml += '</div>';
        recentResults.innerHTML = recentHtml;
    }
}

// 处理导出
async function handleExport() {
    try {
        const response = await fetch('/api/export');
        const result = await response.json();

        if (result.success) {
            // 创建下载链接
            const blob = new Blob([JSON.stringify(result.data, null, 2)], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = result.filename;
            a.click();
            URL.revokeObjectURL(url);

            showToast('导出成功!', 'success');
        } else {
            showToast('导出失败', 'error');
        }
    } catch (error) {
        showToast('请求失败: ' + error.message, 'error');
    }
}

// 处理清空
function handleClear() {
    document.getElementById('content').value = '';
    document.getElementById('result-section').style.display = 'none';

    // 重置耗时显示
    const elapsedTimeElement = document.getElementById('extraction-elapsed-time');
    if (elapsedTimeElement) {
        elapsedTimeElement.textContent = '-';
    }

    currentResult = null;
    currentSegments = [];
    activeSegmentIndex = null;
    showToast('已清空', 'success');
}

// 设置按钮加载状态
function setButtonLoading(btn, isLoading) {
    const btnText = btn.querySelector('.btn-text');
    const spinner = btn.querySelector('.loading-spinner');

    if (isLoading) {
        btnText.style.display = 'inline';
        spinner.style.display = 'inline-block';
        btn.disabled = true;
    } else {
        btnText.style.display = 'inline';
        spinner.style.display = 'none';
        btn.disabled = false;
    }
}

// 显示Toast提示
function showToast(message, type = 'info') {
    const toast = document.getElementById('toast');
    toast.textContent = message;
    toast.className = `toast toast-${type} show`;

    setTimeout(() => {
        toast.classList.remove('show');
    }, 3000);
}

// HTML转义
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// ========== 关键词回溯功能 ==========

// 处理关键词回溯
async function handleTraceback() {
    const keywordId = document.getElementById('keyword-id').value.trim();

    if (!keywordId) {
        showToast('请输入关键词ID', 'error');
        return;
    }

    const btn = document.getElementById('traceback-btn');
    setButtonLoading(btn, true);

    try {
        const response = await fetch('/api/traceback', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                keyword_id: parseInt(keywordId)
            })
        });

        const result = await response.json();

        if (result.success) {
            displayTracebackResult(result.data);
            showToast('回溯成功!', 'success');
        } else {
            showToast('回溯失败: ' + result.error, 'error');
            document.getElementById('traceback-result-section').style.display = 'none';
        }
    } catch (error) {
        showToast('请求失败: ' + error.message, 'error');
        document.getElementById('traceback-result-section').style.display = 'none';
    } finally {
        setButtonLoading(btn, false);
    }
}

// 显示回溯结果
function displayTracebackResult(data) {
    const resultSection = document.getElementById('traceback-result-section');
    const keywordInfo = document.getElementById('keyword-info');
    const sourceSegment = document.getElementById('source-segment');
    const originalComment = document.getElementById('original-comment');

    // 显示关键词信息
    keywordInfo.innerHTML = `
        <div class="info-item">
            <div class="info-label">关键词ID</div>
            <div class="info-value">${data.keyword.keyword_id}</div>
        </div>
        <div class="info-item">
            <div class="info-label">对象</div>
            <div class="info-value">${escapeHtml(data.keyword.keyword_object)}</div>
        </div>
        <div class="info-item">
            <div class="info-label">属性</div>
            <div class="info-value">${escapeHtml(data.keyword.keyword_attribute)}</div>
        </div>
        <div class="info-item">
            <div class="info-label">评价</div>
            <div class="info-value">${escapeHtml(data.keyword.keyword_evaluation)}</div>
        </div>
        <div class="info-item">
            <div class="info-label">正负面情绪</div>
            <div class="info-value">
                <span class="sentiment-badge ${data.keyword.keyword_sentiment}">
                    ${escapeHtml(data.keyword.keyword_sentiment)}
                </span>
            </div>
        </div>
        <div class="info-item">
            <div class="info-label">验证状态</div>
            <div class="info-value">
                ${data.keyword.is_validated ?
                    (data.keyword.validation_result ? '✓ 已验证正确' : '✗ 已验证错误') :
                    '未验证'}
            </div>
        </div>
    `;

    // 显示来源段落
    sourceSegment.innerHTML = `
        <div class="segment-text">${escapeHtml(data.segment.segment_text)}</div>
        <div class="segment-meta">
            <div>段落ID: ${data.segment.segment_id}</div>
            <div>段落序号: 第 ${data.segment.segment_index} 段</div>
            <div>在原文位置: ${data.segment.start_position} - ${data.segment.end_position}</div>
        </div>
    `;

    // 显示原始评论
    const cleanContent = data.comment.original_content.replace(/\\n/g, '');
    originalComment.innerHTML = `
        <div class="comment-text">${escapeHtml(cleanContent)}</div>
        <div class="comment-meta">
            <div class="meta-item">
                <span class="meta-label">评论ID:</span>
                <span>${data.comment.comment_id}</span>
            </div>
            <div class="meta-item">
                <span class="meta-label">数据类型:</span>
                <span>${data.comment.data_type === 'owner' ? '车主口碑' : '游客评论'}</span>
            </div>
            <div class="meta-item">
                <span class="meta-label">提取时间:</span>
                <span>${new Date(data.comment.extraction_time).toLocaleString('zh-CN')}</span>
            </div>
            <div class="meta-item">
                <span class="meta-label">段落数:</span>
                <span>${data.comment.segment_count} 段</span>
            </div>
            <div class="meta-item">
                <span class="meta-label">关键词数:</span>
                <span>${data.comment.keyword_count} 个</span>
            </div>
        </div>
    `;

    resultSection.style.display = 'block';
}

// 清空回溯结果
function handleClearTraceback() {
    document.getElementById('keyword-id').value = '';
    document.getElementById('traceback-result-section').style.display = 'none';

    // 如果有提取结果，重新显示关键词列表
    if (allKeywords.length > 0) {
        displayKeywordList();
    }

    showToast('已清空', 'success');
}

// 显示关键词列表（在回溯Tab的第一列）
function displayKeywordList(selectedIndex = null) {
    const resultSection = document.getElementById('traceback-result-section');
    const keywordInfo = document.getElementById('keyword-info');
    const sourceSegment = document.getElementById('source-segment');
    const originalComment = document.getElementById('original-comment');

    // 显示结果区域
    resultSection.style.display = 'block';

    // 第一列：显示关键词表格
    let html = '<div style="margin-bottom: 12px;"><strong>共 ' + allKeywords.length + ' 个关键词</strong></div>';
    html += '<div class="keywords-list-container">';
    html += '<table class="keywords-table" style="font-size: 13px;">';
    html += '<thead><tr><th style="width: 50px;">#</th><th>对象</th><th>属性</th><th>评价</th><th>情绪</th></tr></thead>';
    html += '<tbody>';

    allKeywords.forEach((kw, index) => {
        const isActive = selectedIndex === index;
        html += `
            <tr class="keyword-table-row ${isActive ? 'active' : ''}" data-index="${index}"
                style="cursor: pointer; transition: all 0.2s;">
                <td><strong>${index + 1}</strong></td>
                <td>${escapeHtml(kw['对象'])}</td>
                <td>${escapeHtml(kw['属性'])}</td>
                <td>${escapeHtml(kw['评价'])}</td>
                <td><span class="sentiment-badge ${kw['正负面情绪']}">${escapeHtml(kw['正负面情绪'])}</span></td>
            </tr>
        `;
    });

    html += '</tbody></table>';
    html += '</div>';
    keywordInfo.innerHTML = html;

    // 第二列：显示所有段落卡片（高亮选中的段落）
    let segmentsHtml = '<div style="margin-bottom: 12px;"><strong>共 ' + currentResult.segments.length + ' 个段落</strong></div>';
    segmentsHtml += '<div class="all-segments-container">';

    currentResult.segments.forEach((seg, segIndex) => {
        // 计算这个段落是否包含选中的关键词
        const hasSelectedKeyword = selectedIndex !== null &&
            allKeywords[selectedIndex].segmentIndex === segIndex;

        const cleanText = seg.text.replace(/\\n/g, '');
        segmentsHtml += `
            <div class="segment-card ${hasSelectedKeyword ? 'highlighted' : ''}" data-segment-index="${segIndex}">
                <div class="segment-card-text">${escapeHtml(cleanText)}</div>
                <div class="segment-card-meta">段落 ${segIndex + 1}</div>
            </div>
        `;
    });

    segmentsHtml += '</div>';
    sourceSegment.innerHTML = segmentsHtml;

    // 第三列：显示原始评论（高亮相关段落）
    if (currentResult) {
        const cleanContent = currentResult.content.replace(/\\n/g, '');
        let commentHtml = '';

        if (selectedIndex !== null) {
            // 需要高亮特定段落
            const selectedKeyword = allKeywords[selectedIndex];
            const segment = currentResult.segments[selectedKeyword.segmentIndex];
            const segmentText = segment.text.replace(/\\n/g, '');

            // 找到段落在原文中的位置
            const before = cleanContent.substring(0, segment.start_index);
            const highlighted = cleanContent.substring(segment.start_index, segment.end_index);
            const after = cleanContent.substring(segment.end_index);

            commentHtml = `
                <div class="comment-text-highlight">
                    ${escapeHtml(before)}<span class="highlight-segment-full">${escapeHtml(highlighted)}</span>${escapeHtml(after)}
                </div>
            `;
        } else {
            // 没有选中关键词，显示全文
            commentHtml = `<div class="comment-text-full">${escapeHtml(cleanContent)}</div>`;
        }

        commentHtml += `
            <div class="comment-meta">
                <div class="meta-item">
                    <span class="meta-label">数据类型:</span>
                    <span>${currentResult.data_type === 'owner' ? '车主口碑' : '游客评论'}</span>
                </div>
                <div class="meta-item">
                    <span class="meta-label">总段落数:</span>
                    <span>${currentResult.segments.length} 段</span>
                </div>
            </div>
        `;

        originalComment.innerHTML = commentHtml;
    }

    // 为表格行添加点击事件
    document.querySelectorAll('.keyword-table-row').forEach(row => {
        row.addEventListener('click', function() {
            const index = parseInt(this.getAttribute('data-index'));
            handleKeywordClick(index);
        });
    });
}

// 处理关键词点击事件
function handleKeywordClick(index) {
    // 重新显示列表，传入选中的索引
    displayKeywordList(index);
}

// ========== 批处理功能 ==========

// 全局变量
let batchData = [];
let selectedItems = [];
let batchResults = [];

// 切换输入模式
function toggleInputMode() {
    const mode = document.querySelector('input[name="input_mode"]:checked').value;
    const singleMode = document.getElementById('single-input-mode');
    const batchMode = document.getElementById('batch-input-mode');

    if (mode === 'single') {
        singleMode.style.display = 'block';
        batchMode.style.display = 'none';
    } else {
        singleMode.style.display = 'none';
        batchMode.style.display = 'block';
    }
}

// Excel文件选择监听
document.addEventListener('DOMContentLoaded', function() {
    const excelFile = document.getElementById('excel-file');
    if (excelFile) {
        excelFile.addEventListener('change', handleExcelFileSelect);
    }

    const selectAllBtn = document.getElementById('select-all-btn');
    const deselectAllBtn = document.getElementById('deselect-all-btn');
    const selectAllCheckbox = document.getElementById('select-all-checkbox');

    if (selectAllBtn) {
        selectAllBtn.addEventListener('click', () => selectAllItems(true));
    }
    if (deselectAllBtn) {
        deselectAllBtn.addEventListener('click', () => selectAllItems(false));
    }
    if (selectAllCheckbox) {
        selectAllCheckbox.addEventListener('change', (e) => selectAllItems(e.target.checked));
    }

    const batchExtractBtn = document.getElementById('batch-extract-btn');
    if (batchExtractBtn) {
        batchExtractBtn.addEventListener('click', handleBatchExtract);
    }

    const cancelBatchBtn = document.getElementById('cancel-batch-btn');
    if (cancelBatchBtn) {
        cancelBatchBtn.addEventListener('click', handleCancelBatch);
    }

    const exportResultsBtn = document.getElementById('export-results-btn');
    if (exportResultsBtn) {
        exportResultsBtn.addEventListener('click', handleExportResults);
    }

    const viewDetailBtn = document.getElementById('view-detail-btn');
    if (viewDetailBtn) {
        viewDetailBtn.addEventListener('click', toggleBatchDetail);
    }
});

// 处理Excel文件选择
async function handleExcelFileSelect(event) {
    const file = event.target.files[0];
    if (!file) return;

    // 显示上传提示
    showToast('正在读取Excel文件...', 'info');

    const formData = new FormData();
    formData.append('file', file);

    try {
        const response = await fetch('/api/upload_excel', {
            method: 'POST',
            body: formData
        });

        const result = await response.json();

        if (result.success) {
            batchData = result.data;
            showToast(`成功读取 ${result.total} 条数据`, 'success');
            displayDataPreview(result.data);
        } else {
            showToast('读取失败: ' + result.error, 'error');
        }
    } catch (error) {
        showToast('上传失败: ' + error.message, 'error');
    }
}

// 显示数据预览
function displayDataPreview(data) {
    const previewSection = document.getElementById('data-preview-section');
    const previewTotal = document.getElementById('preview-total');
    const previewTbody = document.getElementById('preview-tbody');

    previewTotal.textContent = data.length;
    previewTbody.innerHTML = '';

    data.forEach((item, index) => {
        const row = document.createElement('tr');
        const contentPreview = item.content.length > 100 ? item.content.substring(0, 100) + '...' : item.content;

        row.innerHTML = `
            <td><input type="checkbox" class="item-checkbox" data-index="${index}" checked></td>
            <td>${index + 1}</td>
            <td>${getChannelName(item.channel)}</td>
            <td>${getUserTypeName(item.user_type)}</td>
            <td title="${escapeHtml(item.content)}">${escapeHtml(contentPreview)}</td>
        `;

        previewTbody.appendChild(row);
    });

    previewSection.style.display = 'block';

    // 默认全选
    selectedItems = data.map((item, index) => index);
}

// 获取渠道名称
function getChannelName(channel) {
    const names = {
        'autohome': '汽车之家',
        'dongchedi': '懂车帝',
        'yiche': '易车'
    };
    return names[channel] || channel;
}

// 获取用户类型名称
function getUserTypeName(type) {
    return type === 'owner' ? '车主' : '游客';
}

// 全选/取消全选
function selectAllItems(select) {
    const checkboxes = document.querySelectorAll('.item-checkbox');
    const selectAllCheckbox = document.getElementById('select-all-checkbox');

    checkboxes.forEach(cb => {
        cb.checked = select;
    });

    if (selectAllCheckbox) {
        selectAllCheckbox.checked = select;
    }

    if (select) {
        selectedItems = batchData.map((item, index) => index);
    } else {
        selectedItems = [];
    }
}

// 处理批量提取
async function handleBatchExtract() {
    if (selectedItems.length === 0) {
        showToast('请先选择要处理的数据', 'error');
        return;
    }

    const selectedData = selectedItems.map(index => batchData[index]);

    const btn = document.getElementById('batch-extract-btn');
    const btnText = btn.querySelector('.btn-text');
    const originalText = btnText.textContent;

    setButtonLoading(btn, true);
    btnText.textContent = '启动批处理...';

    try {
        // 使用安全批处理API，支持进度跟踪
        const response = await fetch('/api/batch_extract_safe', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                items: selectedData,
                use_parallel: true,
                use_filter: true,
                save_interval: 10  // 每10条保存一次
            })
        });

        const result = await response.json();

        if (result.success) {
            const batchId = result.batch_id;
            showToast(`批处理已启动！批次ID: ${batchId}`, 'success');

            // 初始化进度可视化
            if (typeof BatchProgressVisualizer !== 'undefined') {
                const visualizer = new BatchProgressVisualizer('batch-progress-container', {
                    pollInterval: 500,  // 500ms更频繁更新，适合小批量
                    onComplete: (data) => {
                        showToast(`批处理完成！成功${data.success_count}条，失败${data.failed_count}条`, 'success');
                        btnText.textContent = originalText;
                        setButtonLoading(btn, false);

                        // 显示批处理结果区域
                        const resultSection = document.getElementById('batch-result-section');
                        if (resultSection) {
                            resultSection.style.display = 'block';
                            // 填充最终统计
                            document.getElementById('batch-total').textContent = data.total_count;
                            document.getElementById('batch-success').textContent = data.success_count;
                            document.getElementById('batch-failed').textContent = data.failed_count;
                            document.getElementById('batch-time').textContent = data.elapsed_time + 's';
                        }

                        // 启用导出按钮并保存batch_id
                        const exportBtn = document.getElementById('export-results-btn');
                        if (exportBtn) {
                            exportBtn.disabled = false;
                            exportBtn.setAttribute('data-batch-id', batchId);
                        }
                    },
                    onError: (error) => {
                        showToast('批处理出错: ' + error, 'error');
                        btnText.textContent = originalText;
                        setButtonLoading(btn, false);
                    }
                });

                // 开始监控进度
                visualizer.startMonitoring(batchId);

                // 保存visualizer实例以便后续访问
                window.currentBatchVisualizer = visualizer;
            } else {
                console.error('BatchProgressVisualizer未定义，请检查batch-progress.js是否加载');
                btnText.textContent = originalText;
                setButtonLoading(btn, false);
            }
        } else {
            showToast('批处理启动失败: ' + result.error, 'error');
            btnText.textContent = originalText;
            setButtonLoading(btn, false);
        }
    } catch (error) {
        showToast('批处理启动失败: ' + error.message, 'error');
        btnText.textContent = originalText;
        setButtonLoading(btn, false);
    }
}

// 显示批处理结果
function displayBatchResults(result) {
    const resultSection = document.getElementById('batch-result-section');
    const batchTotal = document.getElementById('batch-total');
    const batchSuccess = document.getElementById('batch-success');
    const batchFailed = document.getElementById('batch-failed');
    const batchTime = document.getElementById('batch-time');

    batchTotal.textContent = result.total;
    batchSuccess.textContent = result.success_count;
    batchFailed.textContent = result.fail_count;
    batchTime.textContent = result.elapsed_time + 's';

    // 填充详细结果表格
    const tbody = document.getElementById('batch-result-tbody');
    tbody.innerHTML = '';

    result.results.forEach(item => {
        const row = document.createElement('tr');

        if (item.success) {
            row.innerHTML = `
                <td>${escapeHtml(item.content_id)}</td>
                <td>${getChannelName(item.channel)}</td>
                <td><span class="sentiment-badge 正面">成功</span></td>
                <td>${item.total_segments}</td>
                <td>${item.total_keywords}</td>
            `;
        } else {
            row.innerHTML = `
                <td>${escapeHtml(item.content_id)}</td>
                <td>-</td>
                <td><span class="sentiment-badge 负面">失败</span></td>
                <td>-</td>
                <td title="${escapeHtml(item.error)}">-</td>
            `;
        }

        tbody.appendChild(row);
    });

    resultSection.style.display = 'block';
}

// 取消批处理
function handleCancelBatch() {
    document.getElementById('data-preview-section').style.display = 'none';
    document.getElementById('batch-result-section').style.display = 'none';
    document.getElementById('batch-detail-section').style.display = 'none';
    document.getElementById('excel-file').value = '';
    batchData = [];
    selectedItems = [];
    batchResults = [];
    showToast('已取消', 'info');
}

// 导出结果
async function handleExportResults() {
    const exportBtn = document.getElementById('export-results-btn');
    const batchId = exportBtn.getAttribute('data-batch-id');

    if (!batchId || batchId === 'null') {
        // 如果没有batch_id，尝试使用前端结果
        if (batchResults.length === 0) {
            showToast('没有结果可导出', 'error');
            return;
        }

        showToast('正在导出...', 'info');

        try {
            const response = await fetch('/api/export_results', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    results: batchResults
                })
            });

            const result = await response.json();

            if (result.success) {
                window.location.href = result.download_url;
                showToast('导出成功！', 'success');
            } else {
                showToast('导出失败: ' + result.error, 'error');
            }
        } catch (error) {
            showToast('导出失败: ' + error.message, 'error');
        }
    } else {
        // 使用batch_id导出（推荐）
        showToast('正在从服务器导出完整结果...', 'info');

        try {
            const response = await fetch('/api/export_results', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    batch_id: batchId
                })
            });

            const result = await response.json();

            if (result.success) {
                window.location.href = result.download_url;
                showToast(`导出成功！共${result.total_rows}条数据`, 'success');
            } else {
                showToast('导出失败: ' + result.error, 'error');
            }
        } catch (error) {
            showToast('导出失败: ' + error.message, 'error');
        }
    }
}

// 切换详情显示
function toggleBatchDetail() {
    const detailSection = document.getElementById('batch-detail-section');
    const viewDetailBtn = document.getElementById('view-detail-btn');

    if (detailSection.style.display === 'none') {
        detailSection.style.display = 'block';
        viewDetailBtn.textContent = '隐藏详情';
    } else {
        detailSection.style.display = 'none';
        viewDetailBtn.textContent = '查看详情';
    }
}
