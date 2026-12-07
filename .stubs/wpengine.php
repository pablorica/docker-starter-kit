<?php

/**
 * WP Engine stubs for Intelephense.
 *
 * This file is for IDE/static analysis only.
 * It should never be loaded by WordPress.
 *
 * WpeCommon comes from WP Engine's must-use plugin (wp-content/mu-plugins/wpengine-common),
 * which only exists on WP Engine servers.
 */

if (!class_exists('WpeCommon')) {
    class WpeCommon
    {
        /**
         * Clears WP Engine's object cache (memcached).
         *
         * @return void
         */
        public static function purge_memcached() {}

        /**
         * Clears WP Engine's page cache (Varnish). With no post ID, clears the whole site.
         *
         * @param int|null $post_id
         * @param bool     $force
         * @return bool
         */
        public static function purge_varnish_cache($post_id = null, $force = false) {}
    }
}
