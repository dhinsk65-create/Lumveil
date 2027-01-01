//!PARAM lv_enable
//!DESC Lumveil Luma Restore: enable/scene gate weight (0 = off, 1 = full)
//!TYPE float
//!MINIMUM 0.0
//!MAXIMUM 1.0
0.0

//!PARAM lv_mode
//!DESC Lumveil Luma Restore: 0.0 = global_tone, 1.0 = local_retinex
//!TYPE float
//!MINIMUM 0.0
//!MAXIMUM 1.0
0.0

//!PARAM lv_shadow_lift
//!DESC Lumveil Luma Restore: shadow lift strength
//!TYPE float
//!MINIMUM 0.0
//!MAXIMUM 2.0
1.0

//!PARAM lv_color_restore
//!DESC Lumveil Luma Restore: saturation recovery strength
//!TYPE float
//!MINIMUM 0.0
//!MAXIMUM 2.0
0.95

//!PARAM lv_highlight_protect
//!DESC Lumveil Luma Restore: highlight protection strength
//!TYPE float
//!MINIMUM 0.0
//!MAXIMUM 1.0
0.88

//!PARAM lv_black_anchor
//!DESC Lumveil Luma Restore: filmic toe black anchor
//!TYPE float
//!MINIMUM 0.0
//!MAXIMUM 1.0
0.25

//!PARAM lv_deband
//!DESC Lumveil Luma Restore: edge-safe debanding and TPDF dither strength
//!TYPE float
//!MINIMUM 0.0
//!MAXIMUM 1.0
0.65

//!PARAM lv_detail_sharp
//!DESC Lumveil Luma Restore: shadow edge sharpening strength
//!TYPE float
//!MINIMUM 0.0
//!MAXIMUM 1.0
0.30

//!PARAM lv_grain
//!DESC Lumveil Luma Restore: subtle flat-shadow film grain
//!TYPE float
//!MINIMUM 0.0
//!MAXIMUM 1.0
0.20

//!PARAM lv_wb_strength
//!DESC Lumveil Luma Restore: shadow white-balance matching strength
//!TYPE float
//!MINIMUM 0.0
//!MAXIMUM 1.0
0.35

//!PARAM lv_wb_r
//!DESC Lumveil Luma Restore: shadow white-balance red/green gain
//!TYPE float
//!MINIMUM 0.75
//!MAXIMUM 1.30
1.0

//!PARAM lv_wb_b
//!DESC Lumveil Luma Restore: shadow white-balance blue/green gain
//!TYPE float
//!MINIMUM 0.75
//!MAXIMUM 1.30
1.0

//!PARAM lv_bright_luma
//!DESC Lumveil Luma Restore: reference luminance of bright regions
//!TYPE float
//!MINIMUM 0.30
//!MAXIMUM 0.75
0.48

//!PARAM lv_gamma_exp
//!DESC Lumveil Luma Restore: overshoot-free auto-exposure gamma for global_tone
//!TYPE float
//!MINIMUM 0.36
//!MAXIMUM 1.0
1.0

//!PARAM lv_overlay
//!DESC Lumveil Luma Restore: 0.0 = normal, 1.0 = dark mask heatmap overlay
//!TYPE float
//!MINIMUM 0.0
//!MAXIMUM 1.0
0.0

//!HOOK MAIN
//!BIND HOOKED
//!SAVE LV_LUMA_DS
//!WIDTH MAIN.w 4 /
//!HEIGHT MAIN.h 4 /
//!COMPONENTS 1
//!WHEN lv_enable 0.001 >
//!DESC Lumveil Luma Restore Pass 1: 1/4 luma downsample

vec4 hook() {
    vec3 rgb = clamp(HOOKED_texOff(0).rgb, 0.0, 1.0);
    float y = dot(rgb, vec3(0.2126, 0.7152, 0.0722));
    return vec4(y, 0.0, 0.0, 1.0);
}

//!HOOK MAIN
//!BIND LV_LUMA_DS
//!SAVE LV_ILLUM_H
//!WIDTH LV_LUMA_DS.w
//!HEIGHT LV_LUMA_DS.h
//!COMPONENTS 1
//!WHEN lv_enable 0.001 >
//!DESC Lumveil Luma Restore Pass 2: horizontal edge-preserving illumination blur

vec4 hook() {
    float c = LV_LUMA_DS_texOff(0).x;
    float sum = c * 0.22;
    float wsum = 0.22;
    // Separable bilateral-like approximation of multi-scale guided filter
    const float offs[5] = float[5](1.0, 2.0, 4.0, 8.0, 14.0);
    const float wgts[5] = float[5](0.18, 0.14, 0.09, 0.05, 0.025);
    const float inv_sigma2 = 1.0 / (2.0 * 0.16 * 0.16);
    for (int i = 0; i < 5; i++) {
        float o = offs[i];
        float s1 = LV_LUMA_DS_texOff(vec2( o, 0.0)).x;
        float s2 = LV_LUMA_DS_texOff(vec2(-o, 0.0)).x;
        float d1 = s1 - c;
        float d2 = s2 - c;
        float w1 = wgts[i] * exp(-d1 * d1 * inv_sigma2);
        float w2 = wgts[i] * exp(-d2 * d2 * inv_sigma2);
        sum += s1 * w1 + s2 * w2;
        wsum += w1 + w2;
    }
    return vec4(sum / max(wsum, 1e-4), 0.0, 0.0, 1.0);
}

//!HOOK MAIN
//!BIND LV_ILLUM_H
//!SAVE LV_ILLUM
//!WIDTH LV_ILLUM_H.w
//!HEIGHT LV_ILLUM_H.h
//!COMPONENTS 1
//!WHEN lv_enable 0.001 >
//!DESC Lumveil Luma Restore Pass 3: vertical edge-preserving illumination blur

vec4 hook() {
    float c = LV_ILLUM_H_texOff(0).x;
    float sum = c * 0.22;
    float wsum = 0.22;
    const float offs[5] = float[5](1.0, 2.0, 4.0, 8.0, 14.0);
    const float wgts[5] = float[5](0.18, 0.14, 0.09, 0.05, 0.025);
    const float inv_sigma2 = 1.0 / (2.0 * 0.16 * 0.16);
    for (int i = 0; i < 5; i++) {
        float o = offs[i];
        float s1 = LV_ILLUM_H_texOff(vec2(0.0,  o)).x;
        float s2 = LV_ILLUM_H_texOff(vec2(0.0, -o)).x;
        float d1 = s1 - c;
        float d2 = s2 - c;
        float w1 = wgts[i] * exp(-d1 * d1 * inv_sigma2);
        float w2 = wgts[i] * exp(-d2 * d2 * inv_sigma2);
        sum += s1 * w1 + s2 * w2;
        wsum += w1 + w2;
    }
    return vec4(clamp(sum / max(wsum, 1e-4), 0.0, 1.0), 0.0, 0.0, 1.0);
}

//!HOOK MAIN
//!BIND LV_LUMA_DS
//!SAVE LV_MACRO
//!WIDTH MAIN.w 16 /
//!HEIGHT MAIN.h 16 /
//!COMPONENTS 1
//!WHEN lv_enable 0.001 >
//!DESC Lumveil Luma Restore Pass 4: 1/16 macro neighborhood illumination

vec4 hook() {
    float sum = 0.0;
    float wsum = 0.0;
    for (int dy = -2; dy <= 2; dy++) {
        for (int dx = -2; dx <= 2; dx++) {
            float w = 1.0 / (1.0 + float(dx * dx + dy * dy) * 0.25);
            sum += LV_LUMA_DS_texOff(vec2(float(dx) * 3.0, float(dy) * 3.0)).x * w;
            wsum += w;
        }
    }
    return vec4(clamp(sum / max(wsum, 1e-4), 0.0, 1.0), 0.0, 0.0, 1.0);
}

//!HOOK MAIN
//!BIND HOOKED
//!BIND LV_ILLUM
//!BIND LV_MACRO
//!WHEN lv_enable 0.001 >
//!DESC Lumveil Luma Restore Pass 5: shadow restoration, debanding, WB, color recovery

float lv_luma(vec3 rgb) {
    return dot(rgb, vec3(0.2126, 0.7152, 0.0722));
}

float lv_sat(vec3 rgb) {
    float cmax = max(rgb.r, max(rgb.g, rgb.b));
    float cmin = min(rgb.r, min(rgb.g, rgb.b));
    return (cmax - cmin) / (cmax + 1e-4);
}

float lv_smooth(float x) {
    float c = clamp(x, 0.0, 1.0);
    return c * c * (3.0 - 2.0 * c);
}

float lv_hash(vec2 p) {
    return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453);
}

float lv_tpdf_dither(vec2 px) {
    float u1 = fract(sin(px.x * 12.9898 + px.y * 78.233) * 43758.5453);
    float u2 = fract(sin(px.x * 39.3468 + px.y * 11.135) * 24634.6345);
    return (u1 + u2 - 1.0);
}

vec4 hook() {
    vec4 src = HOOKED_texOff(0);
    vec3 rgb = clamp(src.rgb, 0.0, 1.0);
    float y = lv_luma(rgb);
    float illum = clamp(LV_ILLUM_tex(HOOKED_pos).x, 0.0, 1.0);
    float macro_illum = clamp(LV_MACRO_tex(HOOKED_pos).x, 0.0, 1.0);

    // Hybrid macro + local dark mask (keeps dark hair in bright scenes untouched)
    float hi_cut = 0.42 - 0.18 * clamp(lv_highlight_protect, 0.0, 1.0);
    float lo_cut = max(0.05, hi_cut - 0.16);
    float macro_dark = lv_smooth((hi_cut - macro_illum) / max(1e-3, hi_cut - lo_cut));
    float hi_loc = hi_cut + 0.08;
    float local_dark = lv_smooth((hi_loc - illum) / max(1e-3, hi_loc - lo_cut));
    float spatial_dark_mask = macro_dark * local_dark * lv_enable;

    // Luminance-based weight for global_tone (avoids local pop-out halos)
    float luma_dark_w = lv_smooth((0.35 - y) / 0.25) * lv_enable;
    float active_mask = (lv_mode < 0.5) ? luma_dark_w : spatial_dark_mask;

    if (active_mask < 0.002 && lv_overlay < 0.5) {
        return src;
    }

    // 3x3 pre-lift gradient for edge-protecting flat mask
    float y_l = lv_luma(HOOKED_texOff(vec2(-1.0,  0.0)).rgb);
    float y_r = lv_luma(HOOKED_texOff(vec2( 1.0,  0.0)).rgb);
    float y_u = lv_luma(HOOKED_texOff(vec2( 0.0, -1.0)).rgb);
    float y_d = lv_luma(HOOKED_texOff(vec2( 0.0,  1.0)).rgb);
    float grad_pre = sqrt((y_r - y_l) * (y_r - y_l) + (y_d - y_u) * (y_d - y_u));
    float flat_pre = lv_smooth((0.020 - grad_pre) / 0.014);

    float y_out = y;
    float max_gain = 1.0 + (7.0 - 1.2 * lv_highlight_protect) * lv_shadow_lift;
    float ratio = 1.0;

    if (lv_mode < 0.5) {
        // global_tone: overshoot-free gamma + highlight roll-off + gentle S-curve + clarity
        float gamma_eff = mix(1.0, clamp(lv_gamma_exp, 0.36, 1.0), clamp(lv_enable, 0.0, 1.0));
        float prelim_lift = clamp((1.0 - gamma_eff) / 0.50, 0.0, 1.0);
        float y_pow = pow(max(y, 1e-5), gamma_eff);
        float hp_w = lv_smooth((y - 0.28) / 0.40) * (0.78 * lv_highlight_protect);
        y_out = clamp(mix(y_pow, y, hp_w), 0.0, 1.0);

        float c_amt = 0.18 * prelim_lift;
        float y_s = y_out * y_out * (3.0 - 2.0 * y_out);
        y_out = clamp(mix(y_out, y_s, c_amt), 0.0, 1.0);

        float clarity = clamp(y_out - illum, -0.12, 0.12);
        y_out = clamp(y_out + clarity * (0.22 * prelim_lift), 0.0, 1.0);

        // Optional Filmic Toe black anchor on deepest blacks only
        if (lv_black_anchor > 0.01) {
            float toe = lv_black_anchor * 0.45;
            float y_toe = y_out * (y_out / (y_out + 0.022 * toe + 1e-5));
            float anchor_w = pow(clamp(1.0 - y / 0.10, 0.0, 1.0), 1.8) * prelim_lift * lv_enable;
            y_out = mix(y_out, y_toe, anchor_w * 0.55);
        }
        ratio = clamp(y_out / (y + 1e-4), 0.0, 7.5);
    } else {
        // local_retinex: local illumination matching to bright-region reference
        float target_illum = max(lv_bright_luma, 0.38);
        float raw_gain = pow(target_illum / (max(illum, 0.015) + 0.025), 0.78 * lv_shadow_lift);
        float local_gain = clamp(1.0 + (raw_gain - 1.0) * spatial_dark_mask, 1.0, max(1.0, max_gain));
        y_out = clamp(y * local_gain, 0.0, 1.0);

        if (lv_black_anchor > 0.01) {
            float toe = lv_black_anchor * 0.45;
            float y_toe = y_out * (y_out / (y_out + 0.022 * toe + 1e-5));
            float anchor_w = pow(clamp(1.0 - y / 0.12, 0.0, 1.0), 1.8) * spatial_dark_mask;
            y_out = mix(y_out, y_toe, anchor_w * 0.55);
        }
        ratio = clamp(y_out / (y + 1e-4), 0.0, max(1.0, max_gain));
    }

    vec3 rgb_lit = rgb * ratio;

    // Ambient-light-matched shadow white balance (G-normalized R/B gain)
    if (lv_wb_strength > 0.01) {
        vec3 wb_gain = vec3(lv_wb_r, 1.0, lv_wb_b);
        float wb_mix = (lv_mode < 0.5)
            ? (0.35 + 0.65 * luma_dark_w) * lv_wb_strength * lv_enable
            : spatial_dark_mask * lv_wb_strength;
        rgb_lit = mix(rgb_lit, rgb_lit * wb_gain, clamp(wb_mix, 0.0, 1.0));
    }

    float y_final = lv_luma(rgb_lit);
    vec3 chroma = rgb_lit - y_final;
    float grad_post = grad_pre * ratio;
    float flat_post = lv_smooth((0.036 - grad_post) / 0.024);
    float edge_cap = lv_smooth((0.080 - grad_post) / 0.025);
    float flat_mask = max(flat_post, flat_pre * edge_cap);
    float lift_scale = clamp((ratio - 1.0) / 4.0, 0.0, 1.0);

    // f3kdb-style edge-safe debanding on flat lifted shadows
    if (lv_deband > 0.01) {
        float y_avg4 = (y_l + y_r + y_u + y_d) * 0.25 * ratio;
        float delta_y = y_avg4 - y_final;
        float thr = 0.012 + 0.010 * lift_scale;
        float w_step = lv_smooth((thr - abs(delta_y)) / max(thr * 0.65, 1e-4));
        float mix_y = clamp(active_mask * flat_mask * w_step * lv_deband * 0.45, 0.0, 0.50);
        y_final = clamp(y_final + delta_y * mix_y, 0.0, 1.0);

        // Chroma smoothing strictly on lifted shadows
        vec3 c_avg4 = (
            HOOKED_texOff(vec2(-2.0,  0.0)).rgb +
            HOOKED_texOff(vec2( 2.0,  0.0)).rgb +
            HOOKED_texOff(vec2( 0.0, -2.0)).rgb +
            HOOKED_texOff(vec2( 0.0,  2.0)).rgb
        ) * 0.25 * ratio;
        vec3 ch_avg4 = c_avg4 - lv_luma(c_avg4);
        float mix_c = clamp(active_mask * (0.35 + 0.65 * flat_mask) * lv_deband * 0.45, 0.0, 0.65);
        chroma = mix(chroma, ch_avg4, mix_c);
    }

    // Shadow-only noise-free edge sharpening on hair/contours
    if (lv_detail_sharp > 0.01) {
        float y_blur = (y_l + y_r + y_u + y_d) * 0.25 * ratio;
        float detail = clamp(y_final - y_blur, -0.08, 0.08);
        float edge_mask = clamp(1.0 - flat_mask, 0.0, 1.0);
        y_final = clamp(y_final + detail * active_mask * edge_mask * lv_detail_sharp * 0.90, 0.0, 1.0);
    }

    // Natural saturation recovery with soft roll-off to avoid neon oversaturation
    float cur_sat = lv_sat(rgb_lit);
    float sat_gap = clamp(0.30 - cur_sat, -0.15, 0.25);
    float lift_amount = clamp((ratio - 1.0) / 2.2, 0.0, 1.0);
    float soft_limit = pow(clamp(1.0 - cur_sat / 0.78, 0.0, 1.0), 1.15);
    float sat_boost = ((lv_color_restore - 1.0) * 0.55 + sat_gap * 0.55 * lv_color_restore) * (0.45 + 0.55 * lift_amount);
    float sat_factor = clamp(1.0 + sat_boost * active_mask * soft_limit, 0.60, 1.48);

    vec3 rgb_restored = clamp(y_final + chroma * sat_factor, 0.0, 1.0);

    // Subtle organic film grain strictly inside flat shadows
    vec2 px = HOOKED_pos * HOOKED_size;
    if (lv_grain > 0.01) {
        float fseed = mod(float(frame), 997.0);
        float g1 = lv_hash(floor(px * 0.5) + vec2(fseed * 17.3, fseed * 7.1)) - 0.5;
        float g2 = lv_hash(floor(px) + vec2(fseed * 31.7, fseed * 13.9)) - 0.5;
        float grain = (0.60 * g1 + 0.40 * g2) * 2.0;
        float amp = 0.014 * lv_grain * active_mask * flat_mask;
        rgb_restored = clamp(rgb_restored + grain * amp, 0.0, 1.0);
    }

    // Lift-scaled deterministic spatial TPDF dither
    if (lv_deband > 0.01) {
        float dither = lv_tpdf_dither(px);
        float dither_amp = ((0.75 + 0.45 * lift_scale) / 255.0) * lv_deband * active_mask * (0.35 + 0.65 * flat_mask);
        rgb_restored = clamp(rgb_restored + dither * dither_amp, 0.0, 1.0);
    }

    // Final blend: bright areas in local_retinex remain bit-identical to input
    vec3 out_rgb = (lv_mode < 0.5)
        ? rgb_restored
        : mix(rgb, rgb_restored, clamp(spatial_dark_mask, 0.0, 1.0));

    if (lv_overlay > 0.5) {
        float m = clamp(active_mask, 0.0, 1.0);
        vec3 heat = vec3(
            clamp(m * 2.0, 0.0, 1.0),
            clamp(1.0 - abs(m - 0.5) * 2.0, 0.0, 1.0),
            clamp(1.0 - m * 1.8, 0.0, 1.0)
        );
        out_rgb = clamp(out_rgb * 0.48 + heat * 0.52, 0.0, 1.0);
    }

    return vec4(out_rgb, src.a);
}
