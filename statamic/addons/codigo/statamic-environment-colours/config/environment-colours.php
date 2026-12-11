<?php

return [

    /*
    |--------------------------------------------------------------------------
    | Enabled
    |--------------------------------------------------------------------------
    |
    | Set ENVIRONMENT_COLOURS_ENABLED=false in a site's .env to switch the
    | colours off there without removing the addon.
    |
    */

    'enabled' => env('ENVIRONMENT_COLOURS_ENABLED', true),

    /*
    |--------------------------------------------------------------------------
    | Detection
    |--------------------------------------------------------------------------
    |
    | How the current environment is found:
    |
    | 'auto'    Match the URL the Control Panel is opened on against each
    |           environment's 'url' first. If none matches, use APP_ENV.
    | 'url'     Only match URLs. Anything else is unrecognised.
    | 'app_env' Only use APP_ENV, matched against each environment's 'app_env'.
    |
    | URLs are compared on host, port and path. http and https count as the
    | same, as do a trailing slash and upper/lower case in the host. Several
    | URLs per environment can be given, separated by commas.
    |
    | An unrecognised environment keeps the normal Control Panel. Remove the
    | 'local' entry below to keep the normal colours on local machines.
    |
    */

    'detect' => env('ENVIRONMENT_COLOURS_DETECT', 'auto'),

    /*
    |--------------------------------------------------------------------------
    | Environments
    |--------------------------------------------------------------------------
    |
    | Checked in order; the first match wins. Add more (e.g. 'uat')
    | with the same keys.
    |
    | label        Text of the badge, also put in front of the browser tab title.
    | description  Tooltip of the badge.
    | colour       Header / stripe colour.          colour_text  Text on it.
    | accent       Badge background.                accent_text  Text on it.
    |
    */

    'environments' => [

        'production' => [
            'url' => env('ENVIRONMENT_COLOURS_PRODUCTION_URL'),
            'app_env' => ['production'],
            'label' => 'LIVE',
            'description' => 'Live production environment',
            'colour' => '#b32d2e',
            'colour_text' => '#ffffff',
            'accent' => '#8a2424',
            'accent_text' => '#ffffff',
        ],

        'staging' => [
            'url' => env('ENVIRONMENT_COLOURS_STAGING_URL'),
            'app_env' => ['staging'],
            'label' => 'STAGING',
            'description' => 'Staging environment',
            'colour' => '#947000',
            'colour_text' => '#ffffff',
            'accent' => '#d5a927',
            'accent_text' => '#211b0a',
        ],

        'local' => [
            'url' => env('ENVIRONMENT_COLOURS_LOCAL_URL'),
            'app_env' => ['local'],
            'label' => 'LOCAL',
            'description' => 'Local development environment',
            'colour' => '#2e7d32',
            'colour_text' => '#ffffff',
            'accent' => '#7ed38a',
            'accent_text' => '#0b2e13',
        ],

    ],

    /*
    |--------------------------------------------------------------------------
    | Display
    |--------------------------------------------------------------------------
    |
    | header        Tint the Control Panel's top bar with the colour.
    | stripe        Coloured line along the top edge of every CP page (also
    |               the login screen), in pixels. 0 turns it off.
    | badge         Show the label in a badge. Position: 'bottom-left',
    |               'bottom-right', 'top-left' or 'top-right'.
    | title_prefix  Put "[LABEL]" in front of the browser tab title.
    |
    */

    'header' => env('ENVIRONMENT_COLOURS_HEADER', true),

    'stripe' => (int) env('ENVIRONMENT_COLOURS_STRIPE', 4),

    'badge' => env('ENVIRONMENT_COLOURS_BADGE', true),

    'badge_position' => env('ENVIRONMENT_COLOURS_BADGE_POSITION', 'bottom-left'),

    'title_prefix' => env('ENVIRONMENT_COLOURS_TITLE_PREFIX', true),

];
