/**
 * Sidebar Layout Transformation Script
 * Injects sidebar navigation into existing HTML without structural changes
 */

(function() {
    'use strict';

    // Wait for DOM to be ready
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initSidebarLayout);
    } else {
        initSidebarLayout();
    }

    function initSidebarLayout() {
        console.log('[Sidebar] Initializing sidebar layout...');

        // Create sidebar navigation
        createSidebarNavigation();

        // Transform existing layout
        transformLayout();

        // Initialize tab switching
        initializeTabSwitching();

        console.log('[Sidebar] Sidebar layout initialized');
    }

    function createSidebarNavigation() {
        // Check if sidebar already exists
        if (document.querySelector('.sidebar-nav-container')) {
            return;
        }

        const navStructure = {
            '测试验证': [
                { tab: 'test', label: '单条测试', icon: '🧪' },
                { tab: 'traceback', label: '关键词回溯', icon: '🔍' },
                { tab: 'compare', label: '效果对比', icon: '⚖️' }
            ],
            '数据分析': [
                { tab: 'statistics', label: '统计分析', icon: '📊' }
            ],
            '批量处理': [
                { tab: 'batch-parse', label: '批量解析', icon: '📝' },
                { tab: 'batch-files', label: '批量文件处理', icon: '📁' },
                { tab: 'batch', label: '批处理测试', icon: '⚡' }
            ],
            'ETL工具': [
                { tab: 'etl-import', label: 'ETL数据导入', icon: '🔄', badge: 'NEW' },
                { tab: 'etl-batch-extract', label: 'ETL批量提取', icon: '🚀', badge: 'NEW' }
            ]
        };

        // Create sidebar container
        const sidebarNav = document.createElement('div');
        sidebarNav.className = 'sidebar-nav-container';

        // Build navigation sections
        for (const [sectionTitle, items] of Object.entries(navStructure)) {
            const section = document.createElement('div');
            section.className = 'nav-section';

            const sectionTitleEl = document.createElement('div');
            sectionTitleEl.className = 'nav-section-title';
            sectionTitleEl.textContent = sectionTitle;
            section.appendChild(sectionTitleEl);

            items.forEach(item => {
                const navItem = document.createElement('a');
                navItem.className = 'sidebar-nav-item';
                navItem.dataset.tab = item.tab;
                navItem.href = '#';
                navItem.innerHTML = `
                    <span class="nav-icon">${item.icon}</span>
                    <span>${item.label}</span>
                    ${item.badge ? `<span style="margin-left:auto;background:var(--accent-primary);color:white;font-size:10px;padding:2px 6px;border-radius:4px;">${item.badge}</span>` : ''}
                `;

                navItem.addEventListener('click', (e) => {
                    e.preventDefault();
                    switchToTab(item.tab);
                });

                section.appendChild(navItem);
            });

            sidebarNav.appendChild(section);
        }

        // Add sidebar status at bottom
        const statusSection = document.createElement('div');
        statusSection.style.cssText = 'position:fixed;bottom:0;left:0;width:260px;padding:16px 20px;border-top:1px solid #1a2942;background:#0a1628;z-index:1000;';
        statusSection.innerHTML = `
            <div style="display:flex;align-items:center;gap:10px;padding:12px;background:#162032;border-radius:8px;">
                <div style="width:8px;height:8px;border-radius:50%;background:#10b981;box-shadow:0 0 0 2px #0a1628,0 0 0 4px rgba(16,185,129,0.2);"></div>
                <span style="font-size:12px;color:#94a3b8;">系统运行正常</span>
            </div>
        `;

        document.body.appendChild(sidebarNav);
        document.body.appendChild(statusSection);
    }

    function transformLayout() {
        // Hide original header with tabs
        const originalHeader = document.querySelector('.header');
        if (originalHeader) {
            originalHeader.style.display = 'none';
        }

        // Hide original tabs navigation
        const originalTabs = document.querySelector('.tabs');
        if (originalTabs) {
            originalTabs.style.display = 'none';
        }

        // Wrap main content
        const mainContent = document.querySelector('.container > *:not(.header):not(.tabs)');
        if (mainContent) {
            mainContent.classList.add('main-content-wrapper');
        }

        // Transform tab-content sections
        document.querySelectorAll('.tab-content').forEach(tab => {
            tab.style.background = 'white';
            tab.style.border = '1px solid #e2e8f0';
            tab.style.borderRadius = '12px';
            tab.style.boxShadow = '0 1px 2px rgba(0,0,0,0.05)';
            tab.style.padding = '24px';
        });
    }

    function initializeTabSwitching() {
        // Get current active tab from original tabs
        const activeTabBtn = document.querySelector('.tab-btn.active');
        const initialTab = activeTabBtn ? activeTabBtn.dataset.tab : 'test';

        // Set initial active state in sidebar
        switchToTab(initialTab);
    }

    function switchToTab(tabName) {
        // Update sidebar nav items
        document.querySelectorAll('.sidebar-nav-item').forEach(item => {
            item.classList.remove('active');
            if (item.dataset.tab === tabName) {
                item.classList.add('active');
            }
        });

        // Update original tab buttons (hidden but we keep them in sync)
        document.querySelectorAll('.tab-btn').forEach(btn => {
            btn.classList.remove('active');
            if (btn.dataset.tab === tabName) {
                btn.classList.add('active');
            }
        });

        // Show/hide tab content
        document.querySelectorAll('.tab-content').forEach(content => {
            content.style.display = 'none';
            content.classList.remove('active');
        });

        const targetTab = document.getElementById(tabName + '-tab');
        if (targetTab) {
            targetTab.style.display = 'block';
            targetTab.classList.add('active');
        }

        // Update page title
        const tabLabels = {
            'test': '单条测试',
            'traceback': '关键词回溯',
            'compare': '效果对比',
            'statistics': '统计分析',
            'batch-parse': '批量解析',
            'batch-files': '批量文件处理',
            'batch': '批处理测试',
            'etl-import': 'ETL数据导入',
            'etl-batch-extract': 'ETL批量提取'
        };

        // Update document title
        document.title = tabLabels[tabName] + ' - AI关键词提取验证工具';

        // Scroll to top
        window.scrollTo(0, 0);

        console.log('[Sidebar] Switched to tab:', tabName);
    }

    // Expose switchToTab globally for compatibility
    window.switchToTab = switchToTab;

    // Mobile menu toggle
    if (window.innerWidth <= 1024) {
        const toggleBtn = document.createElement('button');
        toggleBtn.className = 'mobile-menu-toggle';
        toggleBtn.innerHTML = '☰';
        toggleBtn.addEventListener('click', () => {
            document.querySelector('.container').classList.toggle('sidebar-open');
        });
        document.body.appendChild(toggleBtn);
    }

})();
