<?php

namespace Codigo\EnvironmentColours;

use Codigo\EnvironmentColours\Console\StatusCommand;
use Illuminate\Support\Facades\View;
use Statamic\Providers\AddonServiceProvider;

class ServiceProvider extends AddonServiceProvider
{
    protected $commands = [
        StatusCommand::class,
    ];

    public function register()
    {
        parent::register();

        $this->mergeConfigFrom(__DIR__.'/../config/environment-colours.php', 'environment-colours');

        $this->app->bind(Environment::class, fn ($app) => new Environment($app['config']->get('environment-colours', [])));
    }

    public function bootAddon()
    {
        $this->loadViewsFrom(__DIR__.'/../resources/views', 'environment-colours');

        $this->publishes([
            __DIR__.'/../config/environment-colours.php' => config_path('environment-colours.php'),
        ], 'environment-colours-config');

        // The CP <head> partial (Statamic 5 and 6, also on the login screen)
        // ends with @stack('head'): add the colours there on every CP page.
        View::composer('statamic::partials.head', function ($view) {
            $env = $this->app->make(Environment::class)->current();

            if (! $env) {
                return;
            }

            $config = config('environment-colours');

            $view->getFactory()->startPush('head', view('environment-colours::head', [
                'env' => $env,
                'display' => [
                    'header' => (bool) ($config['header'] ?? true),
                    'stripe' => (int) ($config['stripe'] ?? 4),
                    'badge' => (bool) ($config['badge'] ?? true),
                    'badge_position' => $config['badge_position'] ?? 'bottom-left',
                    'title_prefix' => (bool) ($config['title_prefix'] ?? true),
                ],
            ])->render());
        });
    }
}
