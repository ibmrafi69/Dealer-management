/**
 * Topbar Navigation Handlers:
 * 1. User Profile Dropdown
 * 2. Notification Bell Dropdown & Mark as Read
 * Supports multiple instances across Main Dashboard (select.html) and Base App (base_app.html)
 */
(function () {
    'use strict';

    function initTopbarDropdowns() {
        // --- 1. User Profile Dropdown ---
        const userTriggers = document.querySelectorAll('.topbar-user-profile-btn, #topbar-user-trigger');
        userTriggers.forEach(function (trigger) {
            trigger.removeEventListener('click', handleUserTriggerClick);
            trigger.addEventListener('click', handleUserTriggerClick);
        });

        function handleUserTriggerClick(e) {
            e.stopPropagation();
            e.preventDefault();

            const anchor = this.closest('.topbar-user-dropdown-anchor');
            if (!anchor) return;

            // Close all notification dropdowns if open
            document.querySelectorAll('.topbar-notifications-anchor.open').forEach(function (na) {
                na.classList.remove('open');
                const btn = na.querySelector('.topbar-notifications-btn');
                if (btn) btn.setAttribute('aria-expanded', 'false');
            });

            const isOpen = anchor.classList.contains('open');
            if (isOpen) {
                anchor.classList.remove('open');
                this.setAttribute('aria-expanded', 'false');
            } else {
                anchor.classList.add('open');
                this.setAttribute('aria-expanded', 'true');
            }
        }

        // --- 2. Notification Bell Dropdown ---
        const notifTriggers = document.querySelectorAll('.topbar-notifications-btn, #topbar-notifications-trigger');
        notifTriggers.forEach(function (trigger) {
            trigger.removeEventListener('click', handleNotifTriggerClick);
            trigger.addEventListener('click', handleNotifTriggerClick);
        });

        function handleNotifTriggerClick(e) {
            e.stopPropagation();
            e.preventDefault();

            const anchor = this.closest('.topbar-notifications-anchor');
            if (!anchor) return;

            // Close all user profile dropdowns if open
            document.querySelectorAll('.topbar-user-dropdown-anchor.open').forEach(function (ua) {
                ua.classList.remove('open');
                const btn = ua.querySelector('.topbar-user-profile-btn');
                if (btn) btn.setAttribute('aria-expanded', 'false');
            });

            const isOpen = anchor.classList.contains('open');
            if (isOpen) {
                anchor.classList.remove('open');
                this.setAttribute('aria-expanded', 'false');
            } else {
                anchor.classList.add('open');
                this.setAttribute('aria-expanded', 'true');
            }
        }

        // --- 3. Mark All Notifications as Read ---
        const markAllBtns = document.querySelectorAll('.btn-clear-notifs, #btn-mark-all-read');
        markAllBtns.forEach(function (btn) {
            btn.addEventListener('click', function (e) {
                e.stopPropagation();
                document.querySelectorAll('.notification-item.unread').forEach(function (item) {
                    item.classList.remove('unread');
                });
                document.querySelectorAll('.notification-badge, #notification-badge').forEach(function (badge) {
                    badge.style.display = 'none';
                });
                document.querySelectorAll('.notifications-count-pill, #notif-count-pill').forEach(function (pill) {
                    pill.style.display = 'none';
                });
            });
        });

        // --- 4. Close all dropdowns when clicking outside ---
        document.addEventListener('click', function (e) {
            // Close user dropdowns
            document.querySelectorAll('.topbar-user-dropdown-anchor.open').forEach(function (ua) {
                if (!ua.contains(e.target)) {
                    ua.classList.remove('open');
                    const btn = ua.querySelector('.topbar-user-profile-btn');
                    if (btn) btn.setAttribute('aria-expanded', 'false');
                }
            });

            // Close notification dropdowns
            document.querySelectorAll('.topbar-notifications-anchor.open').forEach(function (na) {
                if (!na.contains(e.target)) {
                    na.classList.remove('open');
                    const btn = na.querySelector('.topbar-notifications-btn');
                    if (btn) btn.setAttribute('aria-expanded', 'false');
                }
            });
        });

        // --- 5. Close dropdowns on Escape key ---
        document.addEventListener('keydown', function (e) {
            if (e.key === 'Escape' || e.key === 'Esc') {
                document.querySelectorAll('.topbar-user-dropdown-anchor.open').forEach(function (ua) {
                    ua.classList.remove('open');
                    const btn = ua.querySelector('.topbar-user-profile-btn');
                    if (btn) btn.setAttribute('aria-expanded', 'false');
                });
                document.querySelectorAll('.topbar-notifications-anchor.open').forEach(function (na) {
                    na.classList.remove('open');
                    const btn = na.querySelector('.topbar-notifications-btn');
                    if (btn) btn.setAttribute('aria-expanded', 'false');
                });
            }
        });
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', initTopbarDropdowns);
    } else {
        initTopbarDropdowns();
    }
})();
