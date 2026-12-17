<?php
/**
 * Plugin Name: FormA11y Kit for Contact Form 7
 * Plugin URI:  https://ironpebblelabs.com/p/form-a11y-kit
 * Description: WCAG 2.2 accessibility & error-handling enhancer for Contact Form 7: focus-to-first-invalid-field, clickable ARIA error summary, deferred per-field announcements, and optional default stylesheet disable.
 * Version:     1.0.0
 * Author:      IronPebble Labs
 * Author URI:  https://ironpebblelabs.com
 * License:     MIT
 * License URI: https://opensource.org/licenses/MIT
 * Text Domain: forma11y-cf7-kit
 * Requires at least: 6.0
 * Requires PHP: 7.4
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

if ( ! defined( 'FORMA11Y_CF7_VERSION' ) ) {
	define( 'FORMA11Y_CF7_VERSION', '1.0.1' );
}
if ( ! defined( 'FORMA11Y_CF7_OPTION_KEY' ) ) {
	define( 'FORMA11Y_CF7_OPTION_KEY', 'forma11y_cf7_settings' );
}

if ( ! function_exists( 'forma11y_cf7_get_settings' ) ) {
/**
 * Return plugin settings merged with safe defaults.
 *
 * @return array{
 *   disable_cf7_css: bool,
 *   enqueue_base_css: bool,
 *   focus_target: string,
 *   summary_heading: string,
 *   announce_delay_ms: int
 * }
 */
function forma11y_cf7_get_settings() {
	$defaults = array(
		'disable_cf7_css'   => false,
		'enqueue_base_css'  => true,
		'focus_target'      => 'summary', // 'summary' or 'first_invalid'
		'summary_heading'   => __( 'Please fix the following errors before submitting:', 'forma11y-cf7-kit' ),
		'announce_delay_ms' => 500,
	);

	$saved = get_option( FORMA11Y_CF7_OPTION_KEY, array() );
	if ( ! is_array( $saved ) ) {
		$saved = array();
	}

	$merged = wp_parse_args( $saved, $defaults );
	$merged['disable_cf7_css']   = (bool) apply_filters( 'forma11y_cf7_disable_default_css', $merged['disable_cf7_css'] );
	$merged['enqueue_base_css']  = (bool) apply_filters( 'forma11y_cf7_enqueue_base_css', $merged['enqueue_base_css'] );
	$filtered_focus              = (string) apply_filters( 'forma11y_cf7_focus_target', $merged['focus_target'] );
	$merged['focus_target']      = in_array( $filtered_focus, array( 'summary', 'first_invalid' ), true )
		? $filtered_focus
		: 'summary';
	$merged['summary_heading']   = (string) apply_filters( 'forma11y_cf7_error_summary_heading', $merged['summary_heading'] );
	$merged['announce_delay_ms'] = max( 150, min( 1500, absint( $merged['announce_delay_ms'] ) ) );

	return $merged;
}
}

/**
 * Optionally disable Contact Form 7's default stylesheet so themes retain full CSS control.
 */
function forma11y_cf7_maybe_disable_default_css( $load ) {
	$settings = forma11y_cf7_get_settings();
	if ( ! empty( $settings['disable_cf7_css'] ) ) {
		return false;
	}
	return $load;
}
add_filter( 'wpcf7_load_css', 'forma11y_cf7_maybe_disable_default_css', 20 );

/**
 * Enqueue accessible error-handling JS and optional base CSS on frontend pages.
 */
function forma11y_cf7_enqueue_assets() {
	if ( is_admin() ) {
		return;
	}

	$settings = forma11y_cf7_get_settings();
	$base_url = plugin_dir_url( __FILE__ );

	if ( ! empty( $settings['enqueue_base_css'] ) ) {
		wp_enqueue_style(
			'forma11y-cf7-base',
			$base_url . 'assets/forma11y-cf7.css',
			array(),
			FORMA11Y_CF7_VERSION
		);
	}

	wp_enqueue_script(
		'forma11y-cf7-a11y',
		$base_url . 'assets/forma11y-cf7.js',
		array(),
		FORMA11Y_CF7_VERSION,
		true
	);

	wp_localize_script(
		'forma11y-cf7-a11y',
		'FormA11yCF7Config',
		array(
			'focusTarget'     => $settings['focus_target'],
			'summaryHeading'  => $settings['summary_heading'],
			'announceDelayMs' => $settings['announce_delay_ms'],
			'singleErrorText' => __( 'There is 1 error in this form:', 'forma11y-cf7-kit' ),
			'multiErrorText'  => __( 'There are %d errors in this form:', 'forma11y-cf7-kit' ),
			'successFallback' => __( 'Form submitted successfully.', 'forma11y-cf7-kit' ),
		)
	);
}
add_action( 'wp_enqueue_scripts', 'forma11y_cf7_enqueue_assets', 30 );

/**
 * Mark CF7 forms with the deterministic FormA11y data attribute hook.
 */
function forma11y_cf7_decorate_form_attributes( $atts ) {
	if ( ! is_array( $atts ) ) {
		$atts = array();
	}
	$atts['data-forma11y-cf7'] = '1';
	return $atts;
}
add_filter( 'wpcf7_form_additional_atts', 'forma11y_cf7_decorate_form_attributes', 20 );

/**
 * Register Settings -> FormA11y CF7 admin options page.
 */
function forma11y_cf7_register_settings() {
	register_setting(
		'forma11y_cf7_group',
		FORMA11Y_CF7_OPTION_KEY,
		array(
			'type'              => 'array',
			'sanitize_callback' => 'forma11y_cf7_sanitize_settings',
			'default'           => array(),
		)
	);

	add_settings_section(
		'forma11y_cf7_main',
		__( 'WCAG 2.2 Error Handling & Stylesheet Control', 'forma11y-cf7-kit' ),
		function () {
			echo '<p>' . esc_html__( 'Configure accessible error summaries, focus management, and Contact Form 7 stylesheet control.', 'forma11y-cf7-kit' ) . '</p>';
		},
		'forma11y-cf7-kit'
	);

	add_settings_field(
		'disable_cf7_css',
		__( 'Disable Default CF7 Stylesheet', 'forma11y-cf7-kit' ),
		function () {
			$s = forma11y_cf7_get_settings();
			echo '<label><input type="checkbox" name="' . esc_attr( FORMA11Y_CF7_OPTION_KEY ) . '[disable_cf7_css]" value="1" ' . checked( $s['disable_cf7_css'], true, false ) . ' /> ';
			echo esc_html__( 'Prevent Contact Form 7 from loading its default stylesheet (wpcf7_load_css = false).', 'forma11y-cf7-kit' ) . '</label>';
		},
		'forma11y-cf7-kit',
		'forma11y_cf7_main'
	);

	add_settings_field(
		'enqueue_base_css',
		__( 'Load FormA11y Base Styles', 'forma11y-cf7-kit' ),
		function () {
			$s = forma11y_cf7_get_settings();
			echo '<label><input type="checkbox" name="' . esc_attr( FORMA11Y_CF7_OPTION_KEY ) . '[enqueue_base_css]" value="1" ' . checked( $s['enqueue_base_css'], true, false ) . ' /> ';
			echo esc_html__( 'Load minimal accessible focus rings, error summary banner, and visually-hidden utilities.', 'forma11y-cf7-kit' ) . '</label>';
		},
		'forma11y-cf7-kit',
		'forma11y_cf7_main'
	);

	add_settings_field(
		'focus_target',
		__( 'Focus Target on Failed Submit', 'forma11y-cf7-kit' ),
		function () {
			$s = forma11y_cf7_get_settings();
			$name = esc_attr( FORMA11Y_CF7_OPTION_KEY ) . '[focus_target]';
			echo '<select name="' . $name . '">';
			echo '<option value="summary" ' . selected( $s['focus_target'], 'summary', false ) . '>' . esc_html__( 'ARIA Error Summary Banner (Recommended for multi-field forms)', 'forma11y-cf7-kit' ) . '</option>';
			echo '<option value="first_invalid" ' . selected( $s['focus_target'], 'first_invalid', false ) . '>' . esc_html__( 'First Invalid Field Directly', 'forma11y-cf7-kit' ) . '</option>';
			echo '</select>';
		},
		'forma11y-cf7-kit',
		'forma11y_cf7_main'
	);

	add_settings_field(
		'summary_heading',
		__( 'Error Summary Heading', 'forma11y-cf7-kit' ),
		function () {
			$s = forma11y_cf7_get_settings();
			echo '<input type="text" class="regular-text" name="' . esc_attr( FORMA11Y_CF7_OPTION_KEY ) . '[summary_heading]" value="' . esc_attr( $s['summary_heading'] ) . '" />';
		},
		'forma11y-cf7-kit',
		'forma11y_cf7_main'
	);
}
add_action( 'admin_init', 'forma11y_cf7_register_settings' );

/**
 * Sanitize saved settings.
 */
function forma11y_cf7_sanitize_settings( $raw ) {
	if ( ! is_array( $raw ) ) {
		$raw = array();
	}
	return array(
		'disable_cf7_css'   => ! empty( $raw['disable_cf7_css'] ),
		'enqueue_base_css'  => ! empty( $raw['enqueue_base_css'] ),
		'focus_target'      => ( isset( $raw['focus_target'] ) && 'first_invalid' === $raw['focus_target'] ) ? 'first_invalid' : 'summary',
		'summary_heading'   => isset( $raw['summary_heading'] ) ? sanitize_text_field( wp_unslash( $raw['summary_heading'] ) ) : '',
		'announce_delay_ms' => isset( $raw['announce_delay_ms'] ) ? max( 150, min( 1500, absint( $raw['announce_delay_ms'] ) ) ) : 500,
	);
}

/**
 * Register options menu entry.
 */
function forma11y_cf7_add_admin_menu() {
	add_options_page(
		__( 'FormA11y CF7 Kit', 'forma11y-cf7-kit' ),
		__( 'FormA11y CF7', 'forma11y-cf7-kit' ),
		'manage_options',
		'forma11y-cf7-kit',
		function () {
			if ( ! current_user_can( 'manage_options' ) ) {
				return;
			}
			echo '<div class="wrap"><h1>' . esc_html__( 'FormA11y Kit for Contact Form 7', 'forma11y-cf7-kit' ) . '</h1>';
			echo '<form method="post" action="options.php">';
			settings_fields( 'forma11y_cf7_group' );
			do_settings_sections( 'forma11y-cf7-kit' );
			submit_button();
			echo '</form></div>';
		}
	);
}
add_action( 'admin_menu', 'forma11y_cf7_add_admin_menu' );
