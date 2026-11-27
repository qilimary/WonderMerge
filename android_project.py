#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""WonderMerge v40 / 2.20.0 — 配合 .github/workflows/build.yml 使用。
本文件放在仓库根目录，保留完整可读源码；无需额外 Python 库。
运行：python3 android_project.py（需要 Java 17），生成 generated_project/。
v40 修复触控、回放与生命周期问题；优化 AI、粒子及缓存，并重绘大小水潭。
"""
from pathlib import Path
import math
import re
import shutil
import struct
import subprocess
import tempfile
import wave
import zlib

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT / 'generated_project'
SOURCES = {
    # build.gradle
    'build.gradle': r'''plugins {
    id 'com.android.application' version '8.13.2' apply false
}
''',

    # settings.gradle
    'settings.gradle': r'''pluginManagement {
    repositories {
        google()
        mavenCentral()
        gradlePluginPortal()
    }
}

dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories {
        google()
        mavenCentral()
    }
}

rootProject.name = "WonderMerge"
include ':app'
''',

    # gradle.properties
    'gradle.properties': r'''org.gradle.jvmargs=-Xmx2048m -Dfile.encoding=UTF-8
android.useAndroidX=false
android.nonTransitiveRClass=true
org.gradle.caching=true
org.gradle.parallel=true
''',

    # app/build.gradle
    'app/build.gradle': r'''plugins {
    id 'com.android.application'
}

android {
    namespace 'com.qili.wondermerge'
    compileSdk 36

    defaultConfig {
        applicationId 'com.qili.wondermerge'
        minSdk 23
        targetSdk 36
        versionCode 23
        versionName '2.20.0'
    }

    androidResources {
        noCompress += ['wav']
    }

    buildTypes {
        debug {
            debuggable false
            minifyEnabled true
            shrinkResources true
            proguardFiles getDefaultProguardFile('proguard-android-optimize.txt'), 'proguard-rules.pro'
        }
        release {
            minifyEnabled false
            proguardFiles getDefaultProguardFile('proguard-android-optimize.txt'), 'proguard-rules.pro'
        }
    }

    compileOptions {
        sourceCompatibility JavaVersion.VERSION_17
        targetCompatibility JavaVersion.VERSION_17
    }
}
''',

    # app/proguard-rules.pro
    'app/proguard-rules.pro': r'''# 当前项目不依赖反射框架，无需额外规则。
''',

    # app/src/main/AndroidManifest.xml
    'app/src/main/AndroidManifest.xml': r'''<manifest xmlns:android="http://schemas.android.com/apk/res/android">
    <uses-permission android:name="android.permission.VIBRATE" />

    <application
        android:allowBackup="true"
        android:hardwareAccelerated="true"
        android:icon="@drawable/game_icon"
        android:label="@string/app_name"
        android:roundIcon="@drawable/game_icon"
        android:supportsRtl="true"
        android:theme="@style/Theme.WonderMerge">
        <activity
            android:name=".MainActivity"
            android:exported="true"
            android:screenOrientation="portrait"
            android:configChanges="orientation|screenSize|keyboardHidden">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
''',

    # app/src/main/res/values/strings.xml
    'app/src/main/res/values/strings.xml': r'''<resources>
    <string name="app_name">万象合成</string>
</resources>
''',

    # app/src/main/res/values/themes.xml
    'app/src/main/res/values/themes.xml': r'''<resources>
    <style name="Theme.WonderMerge" parent="android:style/Theme.Material.Light.NoActionBar">
        <item name="android:fontFamily">sans</item>
        <item name="android:windowFullscreen">true</item>
        <item name="android:windowActionModeOverlay">true</item>
        <item name="android:colorAccent">#FFFFFF</item>
        <item name="android:navigationBarColor">#101B38</item>
        <item name="android:windowLightNavigationBar">false</item>
        <item name="android:windowNoTitle">true</item>
    </style>
</resources>
''',

    # app/src/main/java/com/qili/wondermerge/MainActivity.java
    'app/src/main/java/com/qili/wondermerge/MainActivity.java': r'''package com.qili.wondermerge;

import android.app.Activity;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.Window;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.window.OnBackInvokedCallback;
import android.window.OnBackInvokedDispatcher;

public final class MainActivity extends Activity {
    private GameView gameView;
    private boolean gameResumed;
    private OnBackInvokedCallback backCallback;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        getWindow().setFlags(WindowManager.LayoutParams.FLAG_FULLSCREEN,
                WindowManager.LayoutParams.FLAG_FULLSCREEN);
        getWindow().setStatusBarColor(Color.TRANSPARENT);
        getWindow().setNavigationBarColor(Color.TRANSPARENT);
        gameView = new GameView(this);
        setContentView(gameView);
        if (Build.VERSION.SDK_INT >= 33) {
            backCallback = () -> {
                if (gameView == null || !gameView.handleBackPressed()) finish();
            };
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    OnBackInvokedDispatcher.PRIORITY_DEFAULT, backCallback);
        }
        hideSystemUi();
    }

    private void hideSystemUi() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            getWindow().setDecorFitsSystemWindows(false);
            WindowInsetsController controller = getWindow().getInsetsController();
            if (controller != null) {
                controller.hide(WindowInsets.Type.statusBars() | WindowInsets.Type.navigationBars());
                controller.setSystemBarsBehavior(
                        WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(
                    View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                            | View.SYSTEM_UI_FLAG_FULLSCREEN
                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                            | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN
                            | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
                            | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        }
    }

    @Override
    public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (hasFocus) hideSystemUi();
    }

    @Override
    protected void onResume() {
        super.onResume();
        gameResumed = true;
        hideSystemUi();
        if (gameView != null) {
            gameView.resumeLoop();
        }
    }

    @Override
    protected void onPause() {
        gameResumed = false;
        if (gameView != null) {
            gameView.pauseLoop();
        }
        super.onPause();
    }

    boolean isGameResumed() { return gameResumed; }

    @Override
    protected void onDestroy() {
        if (Build.VERSION.SDK_INT >= 33 && backCallback != null) {
            getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(backCallback);
            backCallback = null;
        }
        if (gameView != null) {
            gameView.dispose();
            gameView = null;
        }
        super.onDestroy();
    }

    @Override
    public void onTrimMemory(int level) {
        super.onTrimMemory(level);
        if (gameView != null && (level >= TRIM_MEMORY_UI_HIDDEN
                || level == TRIM_MEMORY_RUNNING_LOW || level == TRIM_MEMORY_RUNNING_CRITICAL)) {
            gameView.trimMemory();
        }
    }

    @Override
    public void onLowMemory() {
        super.onLowMemory();
        if (gameView != null) gameView.trimMemory();
    }

    @Override
    public void onBackPressed() {
        if (gameView != null && gameView.handleBackPressed()) {
            return;
        }
        super.onBackPressed();
    }
}
''',

    # app/src/main/java/com/qili/wondermerge/ThemeData.java
    'app/src/main/java/com/qili/wondermerge/ThemeData.java': r'''package com.qili.wondermerge;

import android.graphics.Color;

final class ThemeData {
    enum ThemeKind {
        FRUIT("水果", "清甜果园"),
        JELLYFISH("水母", "澄澈浅海"),
        PLANET("星球", "绚彩星环"),
        FOOD("美食", "美食乐园"),
        BACTERIA("细菌", "微观菌落"),
        WATER("水滴", "水滴世界");

        final String title;
        final String subtitle;

        ThemeKind(String title, String subtitle) {
            this.title = title;
            this.subtitle = subtitle;
        }
    }

    enum GameMode {
        RANDOM("随机模式", "投放后才揭晓下一枚"),
        VISIBLE("可视模式", "同时看见当前与下一枚");

        final String title;
        final String subtitle;

        GameMode(String title, String subtitle) {
            this.title = title;
            this.subtitle = subtitle;
        }
    }

    static final int LEVEL_COUNT = 11;
    static final int MAX_SPAWN_LEVEL = 4;

    static final String[][] NAMES = {
            {"蓝莓", "青柠", "青提", "橘子", "苹果", "蜜桃", "椰子", "哈密瓜", "火龙果", "西瓜", "皇冠西瓜"},
            {"浮浪幼虫", "灯塔水母", "海月水母", "紫纹水母", "霞水母", "箱水母", "狮鬃水母", "黄金水母", "僧帽水母", "星云水母", "月神水母"},
            {"陨石", "月球", "水星", "火星", "金星", "地球", "海王星", "天王星", "土星", "木星", "星环太阳"},
            {"糖果", "马卡龙", "小圆蛋糕", "汉堡", "热狗", "薯条桶", "冰淇淋", "圆形饼干", "大甜甜圈", "双层蛋糕", "披萨"},
            {"球状菌", "杆状菌", "弧形菌", "螺旋菌", "链球菌", "四联球菌", "荚膜菌", "芽孢菌", "菌落团", "荧光菌群", "共生菌星"},
            {"露珠", "小水珠", "水滴", "大水珠", "小水潭", "大水潭", "泡泡", "清泉之心", "潮汐水晶", "水花", "大水泡"}
    };

    static final int[][] PRIMARY = {
            {
                    Color.rgb(42, 92, 218), Color.rgb(188, 221, 91), Color.rgb(135, 204, 95),
                    Color.rgb(252, 137, 24), Color.rgb(222, 41, 57), Color.rgb(255, 165, 112),
                    Color.rgb(125, 83, 49), Color.rgb(207, 221, 119), Color.rgb(235, 55, 132),
                    Color.rgb(48, 154, 87), Color.rgb(239, 190, 56)
            },
            {
                    Color.rgb(64, 218, 245), Color.rgb(242, 249, 252), Color.rgb(103, 198, 248),
                    Color.rgb(175, 111, 245), Color.rgb(255, 111, 143), Color.rgb(72, 221, 210),
                    Color.rgb(233, 92, 169), Color.rgb(255, 204, 67), Color.rgb(170, 204, 252),
                    Color.rgb(145, 105, 245), Color.rgb(229, 218, 255)
            },
            {
                    Color.rgb(136, 92, 69), Color.rgb(235, 240, 248), Color.rgb(189, 146, 92),
                    Color.rgb(225, 100, 66), Color.rgb(241, 195, 112), Color.rgb(75, 153, 226),
                    Color.rgb(75, 128, 229), Color.rgb(137, 230, 230), Color.rgb(126, 129, 238),
                    Color.rgb(236, 185, 128), Color.rgb(255, 193, 69)
            },
            {
                    Color.rgb(255, 105, 167), Color.rgb(155, 198, 82), Color.rgb(229, 158, 74),
                    Color.rgb(244, 205, 142), Color.rgb(224, 77, 60), Color.rgb(248, 184, 54),
                    Color.rgb(139, 220, 187), Color.rgb(231, 171, 79), Color.rgb(190, 151, 236),
                    Color.rgb(245, 139, 179), Color.rgb(244, 153, 58)
            },
            {
                    Color.rgb(77, 226, 193), Color.rgb(114, 218, 91), Color.rgb(61, 207, 183),
                    Color.rgb(130, 107, 235), Color.rgb(236, 91, 153), Color.rgb(248, 181, 73),
                    Color.rgb(79, 189, 229), Color.rgb(155, 217, 89), Color.rgb(191, 107, 231),
                    Color.rgb(67, 228, 204), Color.rgb(169, 247, 116)
            },
            {
                    Color.rgb(226, 250, 255), Color.rgb(74, 221, 225), Color.rgb(76, 169, 246),
                    Color.rgb(91, 123, 238), Color.rgb(103, 226, 211), Color.rgb(24, 143, 187),
                    Color.rgb(243, 156, 222), Color.rgb(83, 224, 207), Color.rgb(133, 164, 255),
                    Color.rgb(77, 198, 242), Color.rgb(170, 201, 255)
            }
    };

    static final int[][] SECONDARY = {
            {
                    Color.rgb(18, 48, 142), Color.rgb(86, 139, 38), Color.rgb(71, 138, 42),
                    Color.rgb(184, 61, 7), Color.rgb(106, 12, 28), Color.rgb(196, 70, 97),
                    Color.rgb(71, 43, 29), Color.rgb(120, 155, 55), Color.rgb(145, 24, 82),
                    Color.rgb(12, 88, 48), Color.rgb(174, 80, 41)
            },
            {
                    Color.rgb(22, 121, 172), Color.rgb(157, 188, 205), Color.rgb(35, 115, 190),
                    Color.rgb(94, 50, 184), Color.rgb(191, 40, 85), Color.rgb(20, 139, 151),
                    Color.rgb(160, 30, 112), Color.rgb(192, 119, 16), Color.rgb(78, 105, 190),
                    Color.rgb(68, 42, 186), Color.rgb(135, 112, 218)
            },
            {
                    Color.rgb(57, 43, 45), Color.rgb(153, 165, 186), Color.rgb(104, 75, 52),
                    Color.rgb(145, 55, 41), Color.rgb(174, 119, 54), Color.rgb(27, 83, 153),
                    Color.rgb(29, 70, 157), Color.rgb(53, 167, 180), Color.rgb(70, 54, 169),
                    Color.rgb(164, 103, 57), Color.rgb(211, 83, 27)
            },
            {
                    Color.rgb(178, 37, 101), Color.rgb(66, 116, 42), Color.rgb(115, 62, 27),
                    Color.rgb(151, 103, 55), Color.rgb(137, 34, 34), Color.rgb(187, 101, 17),
                    Color.rgb(47, 132, 115), Color.rgb(140, 78, 31), Color.rgb(101, 72, 168),
                    Color.rgb(171, 58, 111), Color.rgb(173, 72, 24)
            },
            {
                    Color.rgb(14, 119, 112), Color.rgb(42, 126, 48), Color.rgb(16, 116, 108),
                    Color.rgb(64, 48, 161), Color.rgb(146, 30, 91), Color.rgb(155, 94, 21),
                    Color.rgb(20, 98, 142), Color.rgb(68, 132, 42), Color.rgb(106, 36, 164),
                    Color.rgb(12, 127, 118), Color.rgb(66, 150, 41)
            },
            {
                    Color.rgb(126, 203, 220), Color.rgb(16, 136, 163), Color.rgb(25, 93, 183),
                    Color.rgb(72, 57, 176), Color.rgb(43, 174, 184), Color.rgb(18, 89, 156),
                    Color.rgb(54, 196, 216), Color.rgb(18, 132, 151), Color.rgb(70, 72, 185),
                    Color.rgb(18, 112, 185), Color.rgb(76, 91, 210)
            }
    };

    static final int[] SCORE_VALUES = {1, 3, 6, 10, 15, 21, 28, 36, 45, 60, 100};
    // 水果保持原有手感；蓝莓按要求缩小 20%。其余主题使用清晰但平滑的尺寸梯度。
    private static final float[][] RADIUS_FACTORS = {
            {0.0344f, 0.052f, 0.062f, 0.073f, 0.086f, 0.101f, 0.118f, 0.137f, 0.159f, 0.1995f, 0.2552f},
            {0.038f, 0.048f, 0.060f, 0.074f, 0.090f, 0.108f, 0.129f, 0.152f, 0.178f, 0.2205f, 0.2706f},
            {0.034f, 0.047f, 0.059f, 0.073f, 0.090f, 0.109f, 0.130f, 0.153f, 0.179f, 0.22155f, 0.2728f},
            {0.036f, 0.050f, 0.063f, 0.075f, 0.089f, 0.104f, 0.121f, 0.141f, 0.164f, 0.205f, 0.258f},
            {0.035f, 0.048f, 0.060f, 0.073f, 0.088f, 0.105f, 0.125f, 0.148f, 0.174f, 0.216f, 0.266f},
            {0.034f, 0.047f, 0.059f, 0.072f, 0.086f, 0.101f, 0.118f, 0.137f, 0.159f, 0.198f, 0.252f}
    };

    static String name(ThemeKind theme, int level) {
        return NAMES[theme.ordinal()][Math.max(0, Math.min(LEVEL_COUNT - 1, level))];
    }

    static int primary(ThemeKind theme, int level) {
        return PRIMARY[theme.ordinal()][Math.max(0, Math.min(LEVEL_COUNT - 1, level))];
    }

    static int secondary(ThemeKind theme, int level) {
        return SECONDARY[theme.ordinal()][Math.max(0, Math.min(LEVEL_COUNT - 1, level))];
    }

    static float radiusFactor(ThemeKind theme, int level) {
        int safe = Math.max(0, Math.min(LEVEL_COUNT - 1, level));
        return RADIUS_FACTORS[theme.ordinal()][safe];
    }

    private ThemeData() {
    }
}
''',

    # app/src/main/java/com/qili/wondermerge/GameWorld.java
    'app/src/main/java/com/qili/wondermerge/GameWorld.java': r'''package com.qili.wondermerge;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Random;
import java.util.concurrent.CancellationException;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * 轻量级二维圆形物理世界。
 *
 * 使用固定 120 Hz 时间步、质量/转动惯量、库仑摩擦和低回弹接触，
 * 让堆叠在不同刷新率的手机上都尽量稳定，同时保留合成游戏需要的柔和手感。
 */
final class GameWorld {
    private static final float FIXED_STEP = 1f / 120f;
    private static final int MAX_STEPS_PER_FRAME = 8;
    private static final int SOLVER_ITERATIONS = 7;
    private static final int MAX_PARTICLES = 240;
    private static final int MAX_DIVISION_BODIES = 72;
    private static final float DANGER_LIMIT_SECONDS = 3.45f;
    private static final float MERGE_TRANSITION_MIN_SECONDS = 0.11f;
    private static final float MERGE_TRANSITION_MAX_SECONDS = 0.17f;
    private static final float LINEAR_DAMPING_STEP =
            (float) Math.pow(0.9985, FIXED_STEP * 60f);
    private static final float ANGULAR_DAMPING_STEP =
            (float) Math.pow(0.940, FIXED_STEP * 60f);
    private static final float SQUASH_DAMPING_STEP =
            (float) Math.pow(0.050, FIXED_STEP);

    /** 与 java.util.Random 使用相同序列，可保存内部状态，续局不重置随机流。 */
    static final class StateRandom extends Random {
        private static final long MASK = (1L << 48) - 1;
        private long state;
        @Override public synchronized void setSeed(long seed) {
            super.setSeed(seed);
            state = (seed ^ 0x5DEECE66DL) & MASK;
        }
        @Override protected synchronized int next(int bits) {
            state = (state * 0x5DEECE66DL + 0xBL) & MASK;
            return (int) (state >>> (48 - bits));
        }
        synchronized long savedState() { return state; }
        synchronized void restoreState(long value) { state = value & MASK; }
    }

    static final class Body {
        long id;
        int level;
        float x;
        float y;
        float vx;
        float vy;
        float radius;
        float angle;
        float angularVelocity;
        float age;
        float squash;
        float impactCooldown;
        boolean beingAbsorbed;
        float absorbAge;
        float absorbStartX;
        float absorbStartY;
        float absorbBaseRadius;
        float mergeOffsetX;
        float mergeOffsetY;
        // 连锁吸引只改变绘制位置，不改动真实物理圆心。
        float mergeVisualOffsetX;
        float mergeVisualOffsetY;
        float mergeVisualProgress;
        float divisionCountdown = Float.POSITIVE_INFINITY;
        float jellyLastRawAngle;
        float jellyDesiredAngle;
        float jellyDisplayAngle;
        boolean jellyAngleInitialized;
        float waterTension;
        float waterTensionVelocity;
        private float massRadius = -1f;
        private float cachedMass;
        private float cachedInverseMass;
        private float cachedInverseInertia;

        private void refreshMass() {
            if (massRadius == radius) return;
            massRadius = radius;
            cachedMass = Math.max(1f, radius * radius);
            cachedInverseMass = 1f / cachedMass;
            float inertia = 0.5f * cachedMass * radius * radius;
            cachedInverseInertia = inertia > 0f ? 1f / inertia : 0f;
        }

        Body(long id, int level, float x, float y, float radius) {
            this.id = id;
            this.level = level;
            this.x = x;
            this.y = y;
            this.radius = radius;
        }
    }

    static final class Particle {
        float x;
        float y;
        float vx;
        float vy;
        float life;
        float maxLife;
        float size;
        int level;

        Particle(float x, float y, float vx, float vy, float life, float size, int level) {
            this.x = x;
            this.y = y;
            this.vx = vx;
            this.vy = vy;
            this.life = life;
            this.maxLife = life;
            this.size = size;
            this.level = level;
        }
    }

    static final class MergeEvent {
        final float x;
        final float y;
        final int newLevel;
        final int gainedScore;
        final int comboCount;

        MergeEvent(float x, float y, int newLevel, int gainedScore) {
            this(x, y, newLevel, gainedScore, 0);
        }

        MergeEvent(float x, float y, int newLevel, int gainedScore, int comboCount) {
            this.x = x;
            this.y = y;
            this.newLevel = newLevel;
            this.gainedScore = gainedScore;
            this.comboCount = comboCount;
        }
    }

    static final class ImpactEvent {
        final float strength;

        ImpactEvent(float strength) {
            this.strength = strength;
        }
    }

    static final class DivisionEvent {
        final float x;
        final float y;
        final int level;

        DivisionEvent(float x, float y, int level) {
            this.x = x;
            this.y = y;
            this.level = level;
        }
    }

    private final ArrayList<Body> bodies = new ArrayList<>();
    private final ArrayList<Particle> particles = new ArrayList<>(MAX_PARTICLES);
    private final Particle[] particlePool = new Particle[MAX_PARTICLES];
    private int pooledParticles;
    private final ArrayList<MergeEvent> mergeEvents = new ArrayList<>();
    private final ArrayList<ImpactEvent> impactEvents = new ArrayList<>();
    private final ArrayList<DivisionEvent> divisionEvents = new ArrayList<>();
    // 生成等级与物理随机分流，回放时只需复现物理随机序列，生成表不会打乱分裂、吸引过渡等事件。
    private final StateRandom random = new StateRandom();
    private final StateRandom spawnRandom = new StateRandom();
    // AI 第二层会重复评估许多未来等级，共用候选缓冲区可避免每次决策产生几十个短命数组。
    private final float[] aiFutureCandidateScratch = new float[144];

    private float left;
    private float right;
    private float top;
    private float bottom;
    private float warningLine;
    private float worldWidth = 1f;
    private float gravity = 1f;
    private float accumulator;
    private float strongestImpact;
    // 全局碰撞音效闸门：物体很多时也只汇报最明显的一次撞击，避免轮流触发形成噪声瀑布。
    private float impactEventCooldown;
    private long nextId = 1L;
    private float dangerTime;
    private float dangerProtectionTime;
    private boolean gameOver;
    private int score;
    private int highestLevel;
    private ThemeData.ThemeKind theme = ThemeData.ThemeKind.FRUIT;
    private boolean wormholeActive;
    private float wormholeX;
    private float wormholeY;
    private float wormholeAge;
    private long wormholeTargetId = -1L;
    private boolean bacteriaDivisionEnabled = true;
    private float divisionGlobalCooldown;
    // 连锁合成的可见吸引过渡。吸引仅作用于绘制偏移，真实物理圆心不被拉动。
    private long pendingMergeAId = -1L;
    private long pendingMergeBId = -1L;
    private float pendingMergeAge;
    private float pendingMergeDuration;
    private float pendingStartAX;
    private float pendingStartAY;
    private float pendingStartBX;
    private float pendingStartBY;
    private int pendingComboCount;
    private float pendingComboX;
    private float pendingComboY;

    void configure(float left, float right, float top, float bottom, float warningLine) {
        float oldLeft = this.left;
        float oldTop = this.top;
        float oldWidth = this.right - this.left;
        float oldHeight = this.bottom - this.top;
        float newWidth = Math.max(1f, right - left);
        float newHeight = Math.max(1f, bottom - top);
        boolean canRescale = oldWidth > 1f && oldHeight > 1f && !bodies.isEmpty();

        this.left = left;
        this.right = right;
        this.top = top;
        this.bottom = bottom;
        this.warningLine = warningLine;
        this.worldWidth = newWidth;
        this.gravity = worldWidth * 3.72f;

        if (canRescale && wormholeActive) {
            float sx = newWidth / oldWidth;
            float sy = newHeight / oldHeight;
            wormholeX = left + (wormholeX - oldLeft) * sx;
            wormholeY = top + (wormholeY - oldTop) * sy;
        }

        for (Body body : bodies) {
            if (canRescale) {
                float sx = newWidth / oldWidth;
                float sy = newHeight / oldHeight;
                body.x = left + (body.x - oldLeft) * sx;
                body.y = top + (body.y - oldTop) * sy;
                body.vx *= sx;
                body.vy *= sy;
                body.absorbStartX = left + (body.absorbStartX - oldLeft) * sx;
                body.absorbStartY = top + (body.absorbStartY - oldTop) * sy;
            }
            body.absorbBaseRadius = radiusFor(body.level);
            body.radius = body.absorbBaseRadius;
            body.x = clamp(body.x, left + body.radius, right - body.radius);
            body.y = Math.min(body.y, bottom - body.radius);
        }
    }

    void setTheme(ThemeData.ThemeKind theme) {
        if (theme == null || this.theme == theme) return;
        this.theme = theme;
        for (Body body : bodies) {
            body.absorbBaseRadius = radiusFor(body.level);
            body.radius = body.absorbBaseRadius;
            if (theme == ThemeData.ThemeKind.BACTERIA && isDivisionEligible(body)
                    && body.divisionCountdown == Float.POSITIVE_INFINITY) {
                body.divisionCountdown = nextDivisionDelay();
            }
        }
    }

    void setWarningLine(float warningLine) {
        this.warningLine = clamp(warningLine, top, bottom);
    }

    void setBacteriaDivisionEnabled(boolean enabled) {
        bacteriaDivisionEnabled = enabled;
    }

    void setRunSeed(long seed) {
        random.setSeed(seed ^ 0x6A09E667F3BCC909L);
        spawnRandom.setSeed(seed ^ 0xBB67AE8584CAA73BL);
    }

    void reset() {
        bodies.clear();
        for (int i = 0; i < particles.size(); i++) recycleParticle(particles.get(i));
        particles.clear();
        mergeEvents.clear();
        impactEvents.clear();
        divisionEvents.clear();
        nextId = 1L;
        accumulator = 0f;
        strongestImpact = 0f;
        impactEventCooldown = 0f;
        dangerTime = 0f;
        dangerProtectionTime = 0f;
        gameOver = false;
        score = 0;
        highestLevel = 0;
        wormholeActive = false;
        wormholeAge = 0f;
        wormholeTargetId = -1L;
        divisionGlobalCooldown = 12f + random.nextFloat() * 7f;
        clearPendingMergeTransition();
        pendingComboCount = 0;
        pendingComboX = 0f;
        pendingComboY = 0f;
    }

    int randomSpawnLevel() {
        // 只做一档轻微平滑，低等级仍更常见：27% / 23% / 20% / 17% / 13%。
        return spawnLevelForRoll(spawnRandom.nextInt(100));
    }

    static int spawnLevelForRoll(int roll) {
        int safeRoll = Math.max(0, Math.min(99, roll));
        if (safeRoll < 27) return 0;
        if (safeRoll < 50) return 1;
        if (safeRoll < 70) return 2;
        if (safeRoll < 87) return 3;
        return ThemeData.MAX_SPAWN_LEVEL;
    }

    float radiusFor(int level) {
        int safe = Math.max(0, Math.min(ThemeData.LEVEL_COUNT - 1, level));
        return worldWidth * ThemeData.radiusFactor(theme, safe);
    }

    float spawnYFor(int level) {
        return top + radiusFor(level) + worldWidth * 0.012f;
    }

    void drop(int level, float x) {
        if (gameOver) return;
        int safeLevel = Math.max(0, Math.min(ThemeData.MAX_SPAWN_LEVEL, level));
        float radius = radiusFor(safeLevel);
        Body body = new Body(nextId++, safeLevel,
                clamp(x, left + radius, right - radius), spawnYFor(safeLevel), radius);
        // 不再给物体随机自转；转动只由真实的切向碰撞和滚动产生。
        body.vy = worldWidth * 0.035f;
        body.impactCooldown = 0.09f;
        if (theme == ThemeData.ThemeKind.WATER) {
            body.waterTension = 0.018f;
            body.waterTensionVelocity = -0.12f;
        }
        initializeDivisionTimer(body);
        bodies.add(body);
        highestLevel = Math.max(highestLevel, safeLevel);
    }

    /**
     * 水龙卷分阵施力：大部分水滴被卷起、横向旋转并翻滚，随后仍由正常重力落回。
     * 事件期间短暂暂停危险线累计，避免特效本身直接导致失败。
     */
    boolean triggerWaterTornado(float centerX, int direction, float intensity) {
        if (theme != ThemeData.ThemeKind.WATER || gameOver || bodies.size() < 3) return false;
        float cx = clamp(centerX, left + worldWidth * 0.16f, right - worldWidth * 0.16f);
        float sign = direction >= 0 ? 1f : -1f;
        float force = clamp(intensity, 0.20f, 1.15f);
        int affected = 0;
        for (Body body : bodies) {
            if (body.beingAbsorbed) continue;
            // 每一阵约卷起九成；多阵叠加后几乎所有水滴都会至少被掀动一次。
            if (bodies.size() > 4 && random.nextFloat() > 0.90f) continue;
            float relative = clamp((body.x - cx) / Math.max(1f, worldWidth), -0.75f, 0.75f);
            float weightScale = 1f / (1f + body.level * 0.030f);
            float horizontal = sign * (0.64f + random.nextFloat() * 0.58f)
                    - relative * (0.32f + random.nextFloat() * 0.20f);
            body.vx = clamp(body.vx * 0.32f
                            + worldWidth * horizontal * force * weightScale,
                    -worldWidth * 2.35f, worldWidth * 2.35f);
            float lift = (1.45f + random.nextFloat() * 1.15f) * force * weightScale;
            body.vy = Math.min(body.vy * 0.18f, 0f) - worldWidth * lift;
            body.angularVelocity = clamp(body.angularVelocity
                    + sign * (2.35f + random.nextFloat() * 2.85f) * force,
                    -6.0f, 6.0f);
            body.squash = clamp(body.squash + (random.nextFloat() - 0.45f) * 0.11f,
                    -0.16f, 0.16f);
            body.waterTensionVelocity += (random.nextFloat() - 0.5f) * 0.62f * force;
            body.impactCooldown = Math.max(body.impactCooldown, 0.16f);
            affected++;
        }
        if (affected <= 0) return false;
        dangerTime = 0f;
        dangerProtectionTime = Math.max(dangerProtectionTime, 5.6f);
        impactEventCooldown = Math.max(impactEventCooldown, 0.18f);
        return true;
    }

    boolean startWormhole() {
        if (gameOver || wormholeActive) return false;
        Body target = null;
        int eligibleCount = 0;
        for (Body body : bodies) {
            if (!body.beingAbsorbed
                    && body.level <= ThemeData.MAX_SPAWN_LEVEL
                    && body.age > 0.80f) {
                eligibleCount++;
                // 水塘抽样避免为低频虫洞事件额外创建候选列表。
                if (random.nextInt(eligibleCount) == 0) target = body;
            }
        }
        if (target == null) return false;
        float sideMargin = worldWidth * 0.13f;
        float offset = (random.nextFloat() - 0.5f) * worldWidth * 0.36f;
        wormholeX = clamp(target.x + offset, left + sideMargin, right - sideMargin);
        wormholeY = clamp(target.y - worldWidth * (0.17f + random.nextFloat() * 0.11f),
                top + worldWidth * 0.12f, bottom - worldWidth * 0.20f);
        wormholeAge = 0f;
        wormholeTargetId = target.id;
        wormholeActive = true;

        target.beingAbsorbed = true;
        target.absorbAge = 0f;
        target.absorbStartX = target.x;
        target.absorbStartY = target.y;
        target.absorbBaseRadius = radiusFor(target.level);
        target.vx = 0f;
        target.vy = 0f;
        target.angularVelocity = 0f;
        target.squash = 0f;
        return true;
    }

    void update(float dt) {
        if (dt <= 0f || Float.isNaN(dt) || Float.isInfinite(dt)) return;
        float frameTime = Math.min(dt, 0.05f);
        strongestImpact = 0f;
        impactEventCooldown = Math.max(0f, impactEventCooldown - frameTime);

        if (!gameOver) {
            accumulator += frameTime;
            int steps = 0;
            while (accumulator >= FIXED_STEP && steps < MAX_STEPS_PER_FRAME) {
                updateStep(FIXED_STEP);
                accumulator -= FIXED_STEP;
                steps++;
            }
            if (steps == MAX_STEPS_PER_FRAME && accumulator >= FIXED_STEP) {
                // 严重卡顿时丢弃过旧时间，避免恢复后物体突然“爆炸式”穿透。
                accumulator = 0f;
            }
        } else {
            accumulator = 0f;
        }

        dangerProtectionTime = Math.max(0f, dangerProtectionTime - frameTime);
        if (strongestImpact >= 0.16f && impactEventCooldown <= 0f) {
            impactEvents.add(new ImpactEvent(strongestImpact));
            // 强撞击可以稍快反馈，轻撞击则拉长间隔；最多约每秒两到三次。
            impactEventCooldown = 0.30f + (1f - strongestImpact) * 0.18f;
        }
        updateParticles(frameTime);
        updateDanger(frameTime);
    }

    private void updateStep(float dt) {
        float terminalSpeed = worldWidth * 3.25f;

        if (wormholeActive) wormholeAge += dt;
        for (int bodyIndex = 0; bodyIndex < bodies.size(); bodyIndex++) {
            Body body = bodies.get(bodyIndex);
            body.age += dt;
            if (body.beingAbsorbed) {
                body.mergeOffsetX = 0f;
                body.mergeOffsetY = 0f;
                body.absorbAge += dt;
                float ratio = clamp(body.absorbAge / 1.25f, 0f, 1f);
                float eased = ratio * ratio * (3f - 2f * ratio);
                float pathDx = wormholeX - body.absorbStartX;
                float pathDy = wormholeY - body.absorbStartY;
                float pathLength = (float) Math.sqrt(pathDx * pathDx + pathDy * pathDy);
                float curl = (float) Math.sin(ratio * Math.PI * 4.0)
                        * (1f - ratio) * worldWidth * 0.035f;
                float perpendicularX = pathLength > 0.001f ? -pathDy / pathLength : 0f;
                float perpendicularY = pathLength > 0.001f ? pathDx / pathLength : 0f;
                body.x = lerp(body.absorbStartX, wormholeX, eased) + perpendicularX * curl;
                body.y = lerp(body.absorbStartY, wormholeY, eased) + perpendicularY * curl;
                // 物理半径保持不变并跳过碰撞；视觉缩放交给 GameView，避免每帧重建位图缓存。
                body.radius = body.absorbBaseRadius;
                body.angle = wrapAngle(body.angle + dt * (2.3f + ratio * 5.1f));
                body.squash = 0f;
                if (ratio >= 1f) {
                    bodies.remove(bodyIndex--);
                    wormholeTargetId = -1L;
                }
                continue;
            }
            body.impactCooldown = Math.max(0f, body.impactCooldown - dt);
            body.vy = Math.min(terminalSpeed, body.vy + gravity * dt);
            body.vx *= LINEAR_DAMPING_STEP;
            body.angularVelocity *= ANGULAR_DAMPING_STEP;
            body.angularVelocity = clamp(body.angularVelocity, -4.2f, 4.2f);
            body.x += body.vx * dt;
            body.y += body.vy * dt;
            body.angle = wrapAngle(body.angle + body.angularVelocity * dt);
            body.squash *= SQUASH_DAMPING_STEP;
            if (theme == ThemeData.ThemeKind.WATER) {
                // 表面张力用欠阻尼弹簧表达：受撞击后收缩、鼓胀数次，再自然回稳。
                float tensionAcceleration = -body.waterTension * 40f
                        - body.waterTensionVelocity * 7.2f;
                body.waterTensionVelocity += tensionAcceleration * dt;
                body.waterTension = clamp(body.waterTension
                        + body.waterTensionVelocity * dt, -0.075f, 0.075f);
            } else {
                body.waterTension = 0f;
                body.waterTensionVelocity = 0f;
            }
            if (theme == ThemeData.ThemeKind.JELLYFISH) {
                updateJellyMergeOffset(body);
            } else {
                body.mergeOffsetX = 0f;
                body.mergeOffsetY = 0f;
            }
            if (!isPendingMergeBody(body)) {
                body.mergeVisualOffsetX = 0f;
                body.mergeVisualOffsetY = 0f;
                body.mergeVisualProgress = 0f;
            }
            if (theme == ThemeData.ThemeKind.BACTERIA
                    && bacteriaDivisionEnabled && isDivisionEligible(body)) {
                body.divisionCountdown -= dt;
            }
            resolveBounds(body, true);
        }

        if (wormholeActive && wormholeAge >= 1.55f) {
            wormholeActive = false;
            wormholeTargetId = -1L;
        }

        if (theme == ThemeData.ThemeKind.BACTERIA && bacteriaDivisionEnabled) {
            divisionGlobalCooldown = Math.max(0f, divisionGlobalCooldown - dt);
            if (divisionGlobalCooldown <= 0f) tryDivideOneBacterium();
        }

        // 同级物体接触时优先合成，再处理其余接触，避免被位置修正提前推开。
        // 连锁中的后续一级有 50% 概率先经历 0.11～0.17 秒的快速视觉吸引。
        // 真实物理位置继续正常更新，动画结束时绘制圆心与最终合成圆心完全对齐。
        int comboCount = 0;
        float comboX = 0f;
        float comboY = 0f;
        if (hasPendingMergeTransition()) {
            Body transitionResult = updatePendingMergeTransition(dt);
            if (hasPendingMergeTransition()) {
                // 吸引阶段暂停其余合成，但仍继续正常重力和碰撞，避免整局画面冻结。
                comboCount = -1;
            } else {
                if (transitionResult != null) {
                    comboCount = pendingComboCount + 1;
                    comboX = transitionResult.x;
                    comboY = transitionResult.y;
                } else {
                    // 过渡物体被虫洞等效果移除时，取消这段连击，不能凭空结算奖励。
                    comboCount = 0;
                    comboX = 0f;
                    comboY = 0f;
                }
                pendingComboCount = 0;
            }
        }
        if (comboCount >= 0) {
            Body lastMerged = null;
            for (int chain = comboCount; chain < 8; chain++) {
                lastMerged = mergeOnePair();
                if (lastMerged == null) break;
                comboCount++;
                comboX = lastMerged.x;
                comboY = lastMerged.y;

                MergePair continuation = findMergePair(lastMerged.id);
                if (continuation != null && random.nextFloat() < 0.50f) {
                    startPendingMergeTransition(continuation.a, continuation.b,
                            comboCount, comboX, comboY);
                    break;
                }
            }
            if (!hasPendingMergeTransition() && comboCount >= 3) {
                score += comboCount;
                mergeEvents.add(new MergeEvent(comboX, comboY - worldWidth * 0.030f,
                        -1, comboCount, comboCount));
            }
        }

        for (int iteration = 0; iteration < SOLVER_ITERATIONS; iteration++) {
            resolveBodyCollisions(iteration == 0);
            for (int i = 0, count = bodies.size(); i < count; i++) {
                resolveBounds(bodies.get(i), false);
            }
        }

        settleSlowBodies();
    }

    private void updateJellyMergeOffset(Body body) {
        float jellyPhaseOffset = (body.id % 97L) * 0.6180339f;
        float lifePhase = body.age * (0.43f + (body.id % 5L) * 0.018f) + jellyPhaseOffset;
        body.mergeOffsetX = (float) Math.sin(lifePhase)
                * Math.min(worldWidth * 0.0038f, body.radius * 0.024f);
        body.mergeOffsetY = (float) Math.cos(lifePhase * 0.73f + body.level * 0.31f)
                * Math.min(worldWidth * 0.0026f, body.radius * 0.017f);
    }

    private static final class MergePair {
        final Body a;
        final Body b;
        final float penetration;

        MergePair(Body a, Body b, float penetration) {
            this.a = a;
            this.b = b;
            this.penetration = penetration;
        }
    }

    private Body mergeOnePair() {
        MergePair pair = findMergePair(-1L);
        return pair == null ? null : mergeBodies(pair.a, pair.b);
    }

    /** requiredId >= 0 时，只寻找包含指定物体的可继续连锁组合。 */
    private MergePair findMergePair(long requiredId) {
        Body bestA = null;
        Body bestB = null;
        float bestPenetration = 0f;

        for (int i = 0; i < bodies.size(); i++) {
            Body a = bodies.get(i);
            if (a.beingAbsorbed || a.level >= ThemeData.LEVEL_COUNT - 1) continue;
            for (int j = i + 1; j < bodies.size(); j++) {
                Body b = bodies.get(j);
                if (b.beingAbsorbed || a.level != b.level) continue;
                if (requiredId >= 0L && a.id != requiredId && b.id != requiredId) continue;
                float ax = a.x;
                float ay = a.y;
                float bx = b.x;
                float by = b.y;
                if (theme == ThemeData.ThemeKind.JELLYFISH) {
                    ax += a.mergeOffsetX;
                    ay += a.mergeOffsetY;
                    bx += b.mergeOffsetX;
                    by += b.mergeOffsetY;
                }
                float dx = bx - ax;
                float dy = by - ay;
                float sum = a.radius + b.radius;
                float visualTolerance = theme == ThemeData.ThemeKind.JELLYFISH
                        ? Math.min(worldWidth * 0.0042f,
                        Math.min(a.radius, b.radius) * 0.075f)
                        : 0f;
                float mergeDistance = sum + visualTolerance;
                if (Math.abs(dx) >= mergeDistance || Math.abs(dy) >= mergeDistance) continue;
                float distSq = dx * dx + dy * dy;
                if (distSq >= mergeDistance * mergeDistance) continue;
                float dist = (float) Math.sqrt(Math.max(0.0001f, distSq));
                float penetration = mergeDistance - dist;
                if (penetration > bestPenetration) {
                    bestPenetration = penetration;
                    bestA = a;
                    bestB = b;
                }
            }
        }
        return bestA == null ? null : new MergePair(bestA, bestB, bestPenetration);
    }

    private Body mergeBodies(Body a, Body b) {
        int newLevel = a.level + 1;
        float massA = massFor(a);
        float massB = massFor(b);
        float totalMass = massA + massB;
        float nx = (a.x * massA + b.x * massB) / totalMass;
        float ny = (a.y * massA + b.y * massB) / totalMass;
        float nvx = (a.vx * massA + b.vx * massB) / totalMass * 0.72f;
        float nvy = (a.vy * massA + b.vy * massB) / totalMass * 0.42f
                - worldWidth * 0.024f;
        float spin = (a.angularVelocity + b.angularVelocity) * 0.22f;

        bodies.remove(a);
        bodies.remove(b);

        Body merged = new Body(nextId++, newLevel, nx, ny, radiusFor(newLevel));
        merged.vx = nvx;
        merged.vy = nvy;
        merged.angularVelocity = spin;
        merged.age = Math.max(a.age, b.age);
        merged.squash = 0.125f;
        merged.impactCooldown = 0.12f;
        if (theme == ThemeData.ThemeKind.WATER) {
            merged.squash = 0.145f;
            merged.waterTension = 0.052f;
            merged.waterTensionVelocity = -0.28f;
        }
        initializeDivisionTimer(merged);
        bodies.add(merged);

        int gained = ThemeData.SCORE_VALUES[newLevel];
        score += gained;
        highestLevel = Math.max(highestLevel, newLevel);
        mergeEvents.add(new MergeEvent(nx, ny, newLevel, gained));
        emitParticles(nx, ny, newLevel, 9 + newLevel * 2, 1.14f);
        return merged;
    }

    private boolean hasPendingMergeTransition() {
        return pendingMergeAId >= 0L && pendingMergeBId >= 0L;
    }

    private void startPendingMergeTransition(Body a, Body b, int comboCount,
                                             float comboX, float comboY) {
        pendingMergeAId = a.id;
        pendingMergeBId = b.id;
        pendingMergeAge = 0f;
        pendingMergeDuration = MERGE_TRANSITION_MIN_SECONDS
                + random.nextFloat() * (MERGE_TRANSITION_MAX_SECONDS - MERGE_TRANSITION_MIN_SECONDS);
        pendingStartAX = a.x;
        pendingStartAY = a.y;
        pendingStartBX = b.x;
        pendingStartBY = b.y;
        pendingComboCount = comboCount;
        pendingComboX = comboX;
        pendingComboY = comboY;
        // 不再修改速度或物理坐标，避免吸引动画改变原本的落点与堆叠结果。
        a.mergeVisualOffsetX = 0f;
        a.mergeVisualOffsetY = 0f;
        a.mergeVisualProgress = 0f;
        b.mergeVisualOffsetX = 0f;
        b.mergeVisualOffsetY = 0f;
        b.mergeVisualProgress = 0f;
    }

    private Body updatePendingMergeTransition(float dt) {
        Body a = findBodyById(pendingMergeAId);
        Body b = findBodyById(pendingMergeBId);
        if (a == null || b == null || a.level != b.level || a.beingAbsorbed || b.beingAbsorbed) {
            clearPendingMergeTransition();
            return null;
        }
        pendingMergeAge += dt;
        float ratio = clamp(pendingMergeAge / Math.max(0.01f, pendingMergeDuration), 0f, 1f);
        // 快速缓出后在末段加速贴合。这里使用“当前真实圆心”的动态中点，
        // 所以即使两枚物体仍在受重力或被其他物体推动，画面也始终追随最终合成位置。
        float remain = 1f - ratio;
        float eased = 1f - remain * remain * remain;
        float impactPhase = clamp((ratio - 0.68f) / 0.32f, 0f, 1f);
        float finishBoost = impactPhase * impactPhase * (3f - 2f * impactPhase);
        float visualPull = clamp(eased * 0.88f + finishBoost * 0.12f, 0f, 1f);
        float midpointX = (a.x + b.x) * 0.5f;
        float midpointY = (a.y + b.y) * 0.5f;
        a.mergeVisualOffsetX = (midpointX - a.x) * visualPull;
        a.mergeVisualOffsetY = (midpointY - a.y) * visualPull;
        b.mergeVisualOffsetX = (midpointX - b.x) * visualPull;
        b.mergeVisualOffsetY = (midpointY - b.y) * visualPull;
        a.mergeVisualProgress = ratio;
        b.mergeVisualProgress = ratio;

        // 先轻微鼓起，接触瞬间压紧；只改变绘制形变和旋转，不参与碰撞解算。
        float approachPulse = (float) Math.sin(ratio * Math.PI);
        float impactCompression = finishBoost * 0.030f;
        float transitionSquash = 0.014f + approachPulse * 0.044f + impactCompression;
        a.squash = Math.max(a.squash, transitionSquash);
        b.squash = Math.max(b.squash, transitionSquash);

        float direction = pendingStartBX >= pendingStartAX ? 1f : -1f;
        float spinKick = dt * (0.90f + ratio * 1.70f);
        a.angularVelocity += direction * spinKick;
        b.angularVelocity -= direction * spinKick;
        if (ratio < 1f) return null;
        clearPendingMergeTransition();
        return mergeBodies(a, b);
    }

    private Body findBodyById(long id) {
        for (Body body : bodies) if (body.id == id) return body;
        return null;
    }

    private boolean isPendingMergePair(Body a, Body b) {
        return hasPendingMergeTransition()
                && ((a.id == pendingMergeAId && b.id == pendingMergeBId)
                || (a.id == pendingMergeBId && b.id == pendingMergeAId));
    }

    private boolean isPendingMergeBody(Body body) {
        return hasPendingMergeTransition()
                && (body.id == pendingMergeAId || body.id == pendingMergeBId);
    }

    private void clearPendingMergeTransition() {
        Body a = findBodyById(pendingMergeAId);
        Body b = findBodyById(pendingMergeBId);
        if (a != null) {
            a.mergeVisualOffsetX = 0f;
            a.mergeVisualOffsetY = 0f;
            a.mergeVisualProgress = 0f;
        }
        if (b != null) {
            b.mergeVisualOffsetX = 0f;
            b.mergeVisualOffsetY = 0f;
            b.mergeVisualProgress = 0f;
        }
        pendingMergeAId = -1L;
        pendingMergeBId = -1L;
        pendingMergeAge = 0f;
        pendingMergeDuration = 0f;
    }

    private void resolveBodyCollisions(boolean reportImpact) {
        boolean waterPhysics = theme == ThemeData.ThemeKind.WATER;
        boolean pending = hasPendingMergeTransition();
        int count = bodies.size();
        for (int i = 0; i < count; i++) {
            Body a = bodies.get(i);
            if (a.beingAbsorbed) continue;
            for (int j = i + 1; j < bodies.size(); j++) {
                Body b = bodies.get(j);
                if (b.beingAbsorbed || (pending && isPendingMergePair(a, b))) continue;
                float dx = b.x - a.x;
                float dy = b.y - a.y;
                float sum = a.radius + b.radius;
                // 绝大多数物体相距很远，先做便宜的轴向排除再计算平方距离。
                if (Math.abs(dx) >= sum || Math.abs(dy) >= sum) continue;
                float distSq = dx * dx + dy * dy;
                if (distSq >= sum * sum) continue;

                float dist;
                float nx;
                float ny;
                if (distSq < 0.0001f) {
                    dist = 0.01f;
                    nx = (a.id & 1L) == 0L ? 1f : -1f;
                    ny = 0f;
                } else {
                    dist = (float) Math.sqrt(distSq);
                    nx = dx / dist;
                    ny = dy / dist;
                }

                float invMassA = inverseMass(a);
                float invMassB = inverseMass(b);
                float invMassTotal = invMassA + invMassB;

                // 带容差的质量加权位置修正，反复迭代后仍不会产生明显弹射。
                float penetration = sum - dist;
                float slop = worldWidth * 0.00032f;
                float correction = Math.max(0f, penetration - slop) * 0.52f / invMassTotal;
                a.x -= nx * correction * invMassA;
                a.y -= ny * correction * invMassA;
                b.x += nx * correction * invMassB;
                b.y += ny * correction * invMassB;

                float rvx = b.vx - a.vx;
                float rvy = b.vy - a.vy;
                float velocityAlongNormal = rvx * nx + rvy * ny;
                if (velocityAlongNormal >= 0f) continue;

                float closingSpeed = -velocityAlongNormal;
                float restitution = waterPhysics
                        ? (closingSpeed > worldWidth * 0.72f ? 0.145f : 0.050f)
                        : (closingSpeed > worldWidth * 0.72f ? 0.085f : 0.025f);
                float normalImpulse = -(1f + restitution) * velocityAlongNormal / invMassTotal;
                float ix = normalImpulse * nx;
                float iy = normalImpulse * ny;

                float rax = nx * a.radius;
                float ray = ny * a.radius;
                float rbx = -nx * b.radius;
                float rby = -ny * b.radius;
                applyImpulse(a, -ix, -iy, rax, ray);
                applyImpulse(b, ix, iy, rbx, rby);

                // 在接触点计算切向速度，让摩擦同时影响平移和转动。
                float avx = a.vx - a.angularVelocity * ray;
                float avy = a.vy + a.angularVelocity * rax;
                float bvx = b.vx - b.angularVelocity * rby;
                float bvy = b.vy + b.angularVelocity * rbx;
                float tx = -ny;
                float ty = nx;
                float tangentSpeed = (bvx - avx) * tx + (bvy - avy) * ty;
                float crossA = rax * ty - ray * tx;
                float crossB = rbx * ty - rby * tx;
                float tangentDenominator = invMassTotal
                        + crossA * crossA * inverseInertia(a)
                        + crossB * crossB * inverseInertia(b);
                if (tangentDenominator > 0f) {
                    float tangentImpulse = -tangentSpeed / tangentDenominator;
                    float maxFriction = normalImpulse * (waterPhysics ? 0.25f : 0.38f);
                    tangentImpulse = clamp(tangentImpulse, -maxFriction, maxFriction);
                    float fix = tangentImpulse * tx;
                    float fiy = tangentImpulse * ty;
                    applyImpulse(a, -fix, -fiy, rax, ray);
                    applyImpulse(b, fix, fiy, rbx, rby);
                }

                float squash = Math.min(waterPhysics ? 0.095f : 0.070f,
                        closingSpeed / worldWidth * (waterPhysics ? 0.070f : 0.050f));
                a.squash = Math.max(a.squash, squash);
                b.squash = Math.max(b.squash, squash);
                if (waterPhysics) {
                    float tensionKick = Math.min(0.34f, closingSpeed / worldWidth * 0.20f);
                    a.waterTensionVelocity += tensionKick;
                    b.waterTensionVelocity += tensionKick;
                }
                if (reportImpact && a.impactCooldown <= 0f && b.impactCooldown <= 0f) {
                    recordImpact(closingSpeed);
                    a.impactCooldown = 0.145f;
                    b.impactCooldown = 0.145f;
                }
            }
        }
    }

    private void applyImpulse(Body body, float ix, float iy, float rx, float ry) {
        body.vx += ix * inverseMass(body);
        body.vy += iy * inverseMass(body);
        body.angularVelocity += (rx * iy - ry * ix) * inverseInertia(body);
    }

    private void resolveBounds(Body body, boolean reportImpact) {
        if (body.beingAbsorbed) return;
        boolean waterPhysics = theme == ThemeData.ThemeKind.WATER;
        float r = body.radius;
        if (body.x - r < left) {
            body.x = left + r;
            if (body.vx < 0f) {
                float impact = -body.vx;
                body.vx = impact * (waterPhysics ? 0.075f : 0.045f);
                body.angularVelocity *= 0.72f;
                if (reportImpact && body.impactCooldown <= 0f) {
                    recordImpact(impact);
                    body.impactCooldown = 0.145f;
                }
            }
        } else if (body.x + r > right) {
            body.x = right - r;
            if (body.vx > 0f) {
                float impact = body.vx;
                body.vx = -impact * (waterPhysics ? 0.075f : 0.045f);
                body.angularVelocity *= 0.72f;
                if (reportImpact && body.impactCooldown <= 0f) {
                    recordImpact(impact);
                    body.impactCooldown = 0.145f;
                }
            }
        }

        if (body.y + r > bottom) {
            body.y = bottom - r;
            if (body.vy > 0f) {
                float impact = body.vy;
                body.vy = impact > worldWidth * 0.42f
                        ? -impact * (waterPhysics ? 0.105f : 0.055f) : 0f;
                body.squash = Math.max(body.squash,
                        Math.min(waterPhysics ? 0.115f : 0.085f,
                                impact / worldWidth * (waterPhysics ? 0.078f : 0.055f)));
                if (waterPhysics) {
                    body.waterTensionVelocity += Math.min(0.42f,
                            impact / worldWidth * 0.24f);
                }
                if (reportImpact && body.impactCooldown <= 0f) {
                    recordImpact(impact);
                    body.impactCooldown = 0.165f;
                }
            }

            // 接触迭代会多次调用边界修正；摩擦每个物理步只施加一次。
            if (reportImpact) {
                body.vx *= waterPhysics ? 0.988f : 0.982f;
                float rollingTarget = body.vx / Math.max(1f, r);
                body.angularVelocity += (rollingTarget - body.angularVelocity) * 0.16f;
                if (Math.abs(body.vx) < worldWidth * 0.0014f) body.vx = 0f;
                if (body.vx == 0f && Math.abs(body.angularVelocity) < 0.030f) {
                    body.angularVelocity = 0f;
                }
            }
        }
    }

    private void settleSlowBodies() {
        float floorTolerance = worldWidth * 0.0008f;
        for (int i = 0, count = bodies.size(); i < count; i++) {
            Body body = bodies.get(i);
            if (body.beingAbsorbed) continue;
            if (body.y + body.radius >= bottom - floorTolerance) {
                if (Math.abs(body.vy) < worldWidth * 0.018f) body.vy = 0f;
                if (Math.abs(body.vx) < worldWidth * 0.0014f) body.vx = 0f;
            }
            if (Math.abs(body.angularVelocity) < 0.012f
                    && Math.abs(body.vx) < worldWidth * 0.002f) {
                body.angularVelocity = 0f;
            }
        }
    }

    private void recordImpact(float speed) {
        // 过滤堆叠物体因重力和位置修正产生的细小抖动，只保留真正可感知的落地/碰撞。
        float threshold = worldWidth * 0.145f;
        if (speed <= threshold) return;
        float strength = clamp((speed - threshold) / (worldWidth * 0.90f), 0f, 1f);
        if (strength < 0.12f) return;
        strongestImpact = Math.max(strongestImpact, strength);
    }

    private void updateParticles(float dt) {
        float damping = (float) Math.pow(0.963, dt * 60f);
        int alive = 0;
        int count = particles.size();
        for (int i = 0; i < count; i++) {
            Particle p = particles.get(i);
            p.life -= dt;
            if (p.life <= 0f) {
                recycleParticle(p);
                continue;
            }
            p.vy += gravity * 0.18f * dt;
            p.vx *= damping;
            p.vy *= damping;
            p.x += p.vx * dt;
            p.y += p.vy * dt;
            if (alive != i) particles.set(alive, p);
            alive++;
        }
        if (alive < count) particles.subList(alive, count).clear();
    }

    private void initializeDivisionTimer(Body body) {
        if (theme == ThemeData.ThemeKind.BACTERIA && isDivisionEligible(body)) {
            body.divisionCountdown = nextDivisionDelay();
        } else {
            body.divisionCountdown = Float.POSITIVE_INFINITY;
        }
    }

    private boolean isDivisionEligible(Body body) {
        // 只允许“投放栏中可见”的 1~4 级细菌分裂；0 级没有更小等级，
        // 5 级及以上只由合成产生，不参与自动分裂。
        return !body.beingAbsorbed
                && body.level > 0
                && body.level <= ThemeData.MAX_SPAWN_LEVEL;
    }

    private float nextDivisionDelay() {
        return 56f + random.nextFloat() * 34f;
    }

    private void tryDivideOneBacterium() {
        Body parent = null;
        float mostOverdue = 0f;
        for (Body body : bodies) {
            if (isDivisionEligible(body) && body.divisionCountdown <= mostOverdue) {
                parent = body;
                mostOverdue = body.divisionCountdown;
            }
        }
        if (parent == null) {
            divisionGlobalCooldown = 0.5f;
            return;
        }

        if (bodies.size() >= MAX_DIVISION_BODIES) {
            parent.divisionCountdown = 30f + random.nextFloat() * 16f;
            divisionGlobalCooldown = 8f;
            return;
        }

        int childLevel = parent.level - 1;
        float childRadius = radiusFor(childLevel);
        float separation = (parent.radius + childRadius) * 0.82f;
        float bestX = 0f;
        float bestY = 0f;
        float bestAngle = 0f;
        float bestClearance = -Float.MAX_VALUE;
        int start = random.nextInt(12);

        for (int step = 0; step < 12; step++) {
            float angle = (float) ((start + step) * Math.PI * 2.0 / 12.0);
            float candidateX = parent.x + (float) Math.cos(angle) * separation;
            float candidateY = parent.y + (float) Math.sin(angle) * separation;
            if (candidateX - childRadius < left || candidateX + childRadius > right
                    || candidateY - childRadius < top || candidateY + childRadius > bottom) {
                continue;
            }

            boolean safe = true;
            float nearestClearance = Float.MAX_VALUE;
            for (Body other : bodies) {
                if (other == parent || other.beingAbsorbed) continue;
                float dx = candidateX - other.x;
                float dy = candidateY - other.y;
                float minimum = childRadius + other.radius;
                float allowedOverlap = Math.min(childRadius, other.radius) * 0.12f;
                float safeDistance = minimum - allowedOverlap;
                float distanceSq = dx * dx + dy * dy;
                if (distanceSq < safeDistance * safeDistance) {
                    safe = false;
                    break;
                }
                float distance = (float) Math.sqrt(Math.max(0.0001f, distanceSq));
                nearestClearance = Math.min(nearestClearance, distance - minimum);
            }
            if (safe && nearestClearance > bestClearance) {
                bestClearance = nearestClearance;
                bestX = candidateX;
                bestY = candidateY;
                bestAngle = angle;
            }
        }

        if (bestClearance == -Float.MAX_VALUE) {
            // 空间不足时不连续重试，避免拥挤局面每帧都做邻域扫描。
            parent.divisionCountdown = 22f + random.nextFloat() * 15f;
            divisionGlobalCooldown = 7f;
            return;
        }

        Body child = new Body(nextId++, childLevel, bestX, bestY, childRadius);
        float outwardX = (float) Math.cos(bestAngle);
        float outwardY = (float) Math.sin(bestAngle);
        child.vx = outwardX * worldWidth * 0.055f;
        child.vy = outwardY * worldWidth * 0.045f - worldWidth * 0.025f;
        child.impactCooldown = 0.22f;
        child.squash = 0.075f;
        initializeDivisionTimer(child);
        bodies.add(child);

        // 新生细菌与母体轻微重叠，交给原有物理解算自然推开，因而能真实挤占空间。
        parent.vx -= outwardX * worldWidth * 0.018f;
        parent.vy -= outwardY * worldWidth * 0.014f;
        parent.squash = Math.max(parent.squash, 0.055f);
        parent.divisionCountdown = 64f + random.nextFloat() * 36f;
        divisionGlobalCooldown = 16f + random.nextFloat() * 6f;
        divisionEvents.add(new DivisionEvent(bestX, bestY, childLevel));
        emitParticles(bestX, bestY, childLevel, 12, 0.72f);
    }

    int removeBodyAt(float x, float y) {
        for (int i = bodies.size() - 1; i >= 0; i--) {
            Body body = bodies.get(i);
            if (body.beingAbsorbed) continue;
            float dx = x - body.x;
            float dy = y - body.y;
            float hitRadius = body.radius + worldWidth * 0.008f;
            if (dx * dx + dy * dy > hitRadius * hitRadius) continue;
            bodies.remove(i);
            emitParticles(body.x, body.y, body.level, 18, 1.15f);
            return body.level;
        }
        return -1;
    }

    private void recycleParticle(Particle particle) {
        if (pooledParticles < particlePool.length) particlePool[pooledParticles++] = particle;
    }

    private Particle obtainParticle(float x, float y, float vx, float vy,
                                    float life, float size, int level) {
        if (pooledParticles == 0) return new Particle(x, y, vx, vy, life, size, level);
        Particle p = particlePool[--pooledParticles];
        particlePool[pooledParticles] = null;
        p.x = x; p.y = y; p.vx = vx; p.vy = vy;
        p.life = life; p.maxLife = life; p.size = size; p.level = level;
        return p;
    }

    private void emitParticles(float x, float y, int level, int count, float speedScale) {
        int overflow = particles.size() + count - MAX_PARTICLES;
        if (overflow > 0) {
            int removed = Math.min(overflow, particles.size());
            for (int i = 0; i < removed; i++) recycleParticle(particles.get(i));
            particles.subList(0, removed).clear();
        }
        for (int i = 0; i < count; i++) {
            float angle = (float) (Math.PI * 2.0 * i / count + random.nextFloat() * 0.28);
            float speed = worldWidth * (0.13f + random.nextFloat() * 0.19f) * speedScale;
            particles.add(obtainParticle(x, y,
                    (float) Math.cos(angle) * speed,
                    (float) Math.sin(angle) * speed,
                    0.38f + random.nextFloat() * 0.28f,
                    worldWidth * (0.006f + random.nextFloat() * 0.009f), level));
        }
    }

    private void updateDanger(float dt) {
        if (gameOver) return;
        if (bodies.isEmpty()) {
            dangerTime = Math.max(0f, dangerTime - dt * 2.35f);
            return;
        }
        if (dangerProtectionTime > 0f) {
            dangerTime = Math.max(0f, dangerTime - dt * 4.2f);
            return;
        }
        boolean danger = false;
        for (Body body : bodies) {
            if (body.beingAbsorbed) continue;
            boolean mature = body.age > 1.05f;
            boolean aboveLine = body.y - body.radius < warningLine;
            boolean nearlySettled = Math.abs(body.vy) < worldWidth * 0.48f;
            if (mature && aboveLine && nearlySettled) {
                danger = true;
                break;
            }
        }
        if (danger) {
            dangerTime += dt;
            if (dangerTime >= DANGER_LIMIT_SECONDS) gameOver = true;
        } else {
            dangerTime = Math.max(0f, dangerTime - dt * 2.35f);
        }
    }

    String exportState() {
        if (worldWidth <= 1f || right <= left || bottom <= top) return null;
        try {
            JSONObject root = new JSONObject();
            root.put("version", 3);
            root.put("physicsRandom", random.savedState());
            root.put("spawnRandom", spawnRandom.savedState());
            root.put("nextId", nextId);
            root.put("highest", highestLevel);
            root.put("width", worldWidth);
            root.put("height", bottom - top);
            root.put("left", left);
            root.put("top", top);
            root.put("accumulator", accumulator);
            root.put("protection", dangerProtectionTime);
            root.put("impactCooldown", impactEventCooldown);
            root.put("wormhole", wormholeActive);
            root.put("wormholeAge", wormholeAge);
            root.put("rawWormholeX", wormholeX);
            root.put("rawWormholeY", wormholeY);
            root.put("wormholeTarget", wormholeTargetId);
            root.put("wormholeX", (wormholeX - left) / worldWidth);
            root.put("wormholeY", (wormholeY - top) / Math.max(1f, bottom - top));
            root.put("pendingA", pendingMergeAId);
            root.put("pendingB", pendingMergeBId);
            root.put("pendingAge", pendingMergeAge);
            root.put("pendingDuration", pendingMergeDuration);
            root.put("pendingCombo", pendingComboCount);
            root.put("pendingStartAX", (pendingStartAX - left) / worldWidth);
            root.put("pendingStartBX", (pendingStartBX - left) / worldWidth);
            root.put("score", Math.max(0, score));
            root.put("danger", clamp(dangerTime, 0f, DANGER_LIMIT_SECONDS));
            root.put("divisionCooldown", clamp(divisionGlobalCooldown, 0f, 60f));

            float width = Math.max(1f, right - left);
            float height = Math.max(1f, bottom - top);
            JSONArray savedBodies = new JSONArray();
            for (Body body : bodies) {
                JSONObject item = new JSONObject();
                item.put("id", body.id);
                item.put("level", body.level);
                item.put("nx", (body.x - left) / width);
                item.put("ny", (body.y - top) / height);
                item.put("vx", clamp(body.vx / worldWidth, -4f, 4f));
                item.put("vy", clamp(body.vy / worldWidth, -4f, 4f));
                item.put("angle", body.angle);
                item.put("spin", clamp(body.angularVelocity, -6f, 6f));
                item.put("age", body.age);
                if (body.divisionCountdown != Float.POSITIVE_INFINITY) {
                    item.put("divide", body.divisionCountdown);
                }
                item.put("rawX", body.x);
                item.put("rawY", body.y);
                item.put("rawVx", body.vx);
                item.put("rawVy", body.vy);
                item.put("rawAbsorbX", body.absorbStartX);
                item.put("rawAbsorbY", body.absorbStartY);
                item.put("squash", body.squash);
                item.put("impactCooldown", body.impactCooldown);
                item.put("absorbed", body.beingAbsorbed);
                item.put("absorbAge", body.absorbAge);
                item.put("absorbX", (body.absorbStartX - left) / width);
                item.put("absorbY", (body.absorbStartY - top) / height);
                item.put("waterTension", body.waterTension);
                item.put("waterVelocity", body.waterTensionVelocity);
                savedBodies.put(item);
            }
            root.put("bodies", savedBodies);
            return root.toString();
        } catch (JSONException ignored) {
            return null;
        }
    }

    boolean importState(String encoded) {
        if (encoded == null || encoded.trim().isEmpty()
                || worldWidth <= 1f || right <= left || bottom <= top) {
            return false;
        }
        try {
            JSONObject root = new JSONObject(encoded);
            JSONArray savedBodies = root.optJSONArray("bodies");
            if (savedBodies == null || savedBodies.length() > 2048) return false;
            boolean exact = root.optInt("version", 0) >= 3;

            reset();
            float width = Math.max(1f, right - left);
            float height = Math.max(1f, bottom - top);
            boolean sameBounds = exact && (float) root.optDouble("width", 0) == worldWidth
                    && (float) root.optDouble("height", 0) == height
                    && (float) root.optDouble("left", 0) == left
                    && (float) root.optDouble("top", 0) == top;
            long maxId = 0L;
            int restoredHighest = 0;

            for (int i = 0; i < savedBodies.length(); i++) {
                JSONObject item = savedBodies.optJSONObject(i);
                if (item == null) continue;
                int level = Math.max(0, Math.min(ThemeData.LEVEL_COUNT - 1,
                        item.optInt("level", 0)));
                float radius = radiusFor(level);
                float x = left + clamp((float) item.optDouble("nx", 0.5), 0f, 1f) * width;
                float y = top + clamp((float) item.optDouble("ny", 0.5), 0f, 1f) * height;
                x = clamp(x, left + radius, right - radius);
                y = exact ? top + finite((float) item.optDouble("ny", 0.5), 0.5f) * height
                        : clamp(y, top + radius, bottom - radius);

                long id = Math.max(1L, item.optLong("id", maxId + 1L));
                Body body = new Body(id, level, x, y, radius);
                body.vx = clamp((float) item.optDouble("vx", 0.0), -4f, 4f) * worldWidth;
                body.vy = clamp((float) item.optDouble("vy", 0.0), -4f, 4f) * worldWidth;
                body.angle = wrapAngle((float) item.optDouble("angle", 0.0));
                body.angularVelocity = clamp((float) item.optDouble("spin", 0.0), -6f, 6f);
                body.age = clamp((float) item.optDouble("age", 0.5), 0f, 3600f);
                body.squash = 0f;
                // 恢复后的第一小段时间禁音，避免整堆球在重新落稳时同时发声。
                body.impactCooldown = 0.42f;
                body.beingAbsorbed = false;
                body.absorbBaseRadius = radius;
                if (theme == ThemeData.ThemeKind.BACTERIA && isDivisionEligible(body)) {
                    double savedDivision = item.optDouble("divide", -1.0);
                    body.divisionCountdown = savedDivision >= 0.0
                            ? clamp((float) savedDivision, 0f, 180f)
                            : nextDivisionDelay();
                } else {
                    body.divisionCountdown = Float.POSITIVE_INFINITY;
                }
                if (exact) {
                    if (sameBounds) {
                        body.x = finite((float) item.optDouble("rawX", body.x), body.x);
                        body.y = finite((float) item.optDouble("rawY", body.y), body.y);
                        body.vx = finite((float) item.optDouble("rawVx", body.vx), body.vx);
                        body.vy = finite((float) item.optDouble("rawVy", body.vy), body.vy);
                    }
                    body.age = Math.max(0f, finite((float) item.optDouble("age", body.age), body.age));
                    if (theme == ThemeData.ThemeKind.BACTERIA && item.has("divide")) {
                        body.divisionCountdown = finite((float) item.optDouble("divide", 0), 0f);
                    }
                    body.squash = clamp((float) item.optDouble("squash", 0), -0.2f, 0.2f);
                    body.impactCooldown = clamp((float) item.optDouble("impactCooldown", 0), 0f, 1f);
                    body.beingAbsorbed = item.optBoolean("absorbed", false);
                    body.absorbAge = clamp((float) item.optDouble("absorbAge", 0), 0f, 1.25f);
                    body.absorbStartX = left + finite((float) item.optDouble("absorbX", 0), 0f) * width;
                    body.absorbStartY = top + finite((float) item.optDouble("absorbY", 0), 0f) * height;
                    body.waterTension = clamp((float) item.optDouble("waterTension", 0), -0.075f, 0.075f);
                    body.waterTensionVelocity = finite((float) item.optDouble("waterVelocity", 0), 0f);
                    if (sameBounds) {
                        body.absorbStartX = finite((float) item.optDouble("rawAbsorbX", 0), 0);
                        body.absorbStartY = finite((float) item.optDouble("rawAbsorbY", 0), 0);
                    }
                    if (body.beingAbsorbed && !sameBounds) {
                        body.x = left + finite((float) item.optDouble("nx", 0.5), 0.5f) * width;
                    }
                }
                bodies.add(body);
                maxId = Math.max(maxId, id);
                restoredHighest = Math.max(restoredHighest, level);
            }

            score = Math.max(0, root.optInt("score", 0));
            highestLevel = restoredHighest;
            dangerTime = clamp((float) root.optDouble("danger", 0.0),
                    0f, DANGER_LIMIT_SECONDS - 0.20f);
            dangerProtectionTime = 0f;
            nextId = Math.max(1L, maxId + 1L);
            divisionGlobalCooldown = clamp((float) root.optDouble("divisionCooldown",
                    12f + random.nextFloat() * 7f), 0.5f, 60f);
            accumulator = 0f;
            strongestImpact = 0f;
            impactEventCooldown = 0.45f;
            gameOver = false;
            wormholeActive = false;
            wormholeAge = 0f;
            wormholeTargetId = -1L;
            particles.clear();
            mergeEvents.clear();
            impactEvents.clear();
            divisionEvents.clear();
            if (exact) {
                divisionGlobalCooldown = clamp((float) root.optDouble("divisionCooldown", 0), 0f, 60f);
                nextId = Math.max(nextId, root.optLong("nextId", nextId));
                highestLevel = Math.max(highestLevel, Math.min(10, root.optInt("highest", highestLevel)));
                dangerTime = clamp((float) root.optDouble("danger", 0), 0f, DANGER_LIMIT_SECONDS);
                accumulator = clamp((float) root.optDouble("accumulator", 0), 0f, FIXED_STEP);
                dangerProtectionTime = clamp((float) root.optDouble("protection", 0), 0f, 10f);
                impactEventCooldown = clamp((float) root.optDouble("impactCooldown", 0), 0f, 1f);
                wormholeActive = root.optBoolean("wormhole", false);
                wormholeAge = clamp((float) root.optDouble("wormholeAge", 0), 0f, 1.55f);
                wormholeTargetId = root.optLong("wormholeTarget", -1L);
                wormholeX = left + finite((float) root.optDouble("wormholeX", 0.5), 0.5f) * width;
                wormholeY = top + finite((float) root.optDouble("wormholeY", 0.5), 0.5f) * height;
                if (sameBounds) {
                    wormholeX = finite((float) root.optDouble("rawWormholeX", wormholeX), wormholeX);
                    wormholeY = finite((float) root.optDouble("rawWormholeY", wormholeY), wormholeY);
                }
                pendingMergeAId = root.optLong("pendingA", -1L);
                pendingMergeBId = root.optLong("pendingB", -1L);
                pendingMergeAge = clamp((float) root.optDouble("pendingAge", 0), 0f, 0.2f);
                pendingMergeDuration = clamp((float) root.optDouble("pendingDuration", 0), 0f, 0.2f);
                pendingComboCount = Math.max(0, root.optInt("pendingCombo", 0));
                pendingStartAX = left + finite((float) root.optDouble("pendingStartAX", 0), 0f) * width;
                pendingStartBX = left + finite((float) root.optDouble("pendingStartBX", 0), 0f) * width;
                if (findBodyById(pendingMergeAId) == null || findBodyById(pendingMergeBId) == null) {
                    clearPendingMergeTransition();
                    pendingComboCount = 0;
                }
                if (root.has("physicsRandom")) random.restoreState(root.optLong("physicsRandom", 0));
                if (root.has("spawnRandom")) spawnRandom.restoreState(root.optLong("spawnRandom", 0));
                // 恢复时只重建显示偏移，不推进时间或施加冲量。
                for (Body body : bodies) if (theme == ThemeData.ThemeKind.JELLYFISH) updateJellyMergeOffset(body);
            }
            return true;
        } catch (JSONException | RuntimeException ignored) {
            reset();
            return false;
        }
    }

    List<Body> bodies() {
        return bodies;
    }

    List<Particle> particles() {
        return particles;
    }

    List<MergeEvent> consumeMergeEvents() {
        if (mergeEvents.isEmpty()) return Collections.emptyList();
        ArrayList<MergeEvent> copy = new ArrayList<>(mergeEvents);
        mergeEvents.clear();
        return copy;
    }

    List<ImpactEvent> consumeImpactEvents() {
        if (impactEvents.isEmpty()) return Collections.emptyList();
        ArrayList<ImpactEvent> copy = new ArrayList<>(impactEvents);
        impactEvents.clear();
        return copy;
    }

    List<DivisionEvent> consumeDivisionEvents() {
        if (divisionEvents.isEmpty()) return Collections.emptyList();
        ArrayList<DivisionEvent> copy = new ArrayList<>(divisionEvents);
        divisionEvents.clear();
        return copy;
    }

    int score() {
        return score;
    }

    int highestLevel() {
        return highestLevel;
    }

    boolean isGameOver() {
        return gameOver;
    }

    float dangerRatio() {
        return Math.min(1f, dangerTime / DANGER_LIMIT_SECONDS);
    }

    int bodyCount() {
        return bodies.size();
    }

    boolean isWormholeActive() {
        return wormholeActive;
    }

    float wormholeX() {
        return wormholeX;
    }

    float wormholeY() {
        return wormholeY;
    }

    float wormholePhase() {
        return clamp(wormholeAge / 1.55f, 0f, 1f);
    }

    boolean isCrowdedNearSpawn(float x, float radius) {
        float spawnY = top + radius + worldWidth * 0.012f;
        for (Body body : bodies) {
            if (body.beingAbsorbed) continue;
            float dx = body.x - x;
            float dy = body.y - spawnY;
            float sum = body.radius + radius;
            if (dx * dx + dy * dy < sum * sum * 0.88f) return true;
        }
        return false;
    }

    GameWorld snapshotForAi() {
        GameWorld copy = new GameWorld();
        copy.theme = theme;
        copy.configure(left, right, top, bottom, warningLine);
        for (int i = 0; i < bodies.size(); i++) {
            Body source = bodies.get(i);
            if (source.beingAbsorbed) continue;
            copy.bodies.add(new Body(source.id, source.level,
                    source.x, source.y, source.radius));
        }
        return copy;
    }

    private static void checkAiCancelled() {
        if (Thread.currentThread().isInterrupted()) throw new CancellationException();
    }

    private static final class SimBody {
        int level;
        float x;
        float y;
        float radius;
        boolean influenced;
        int nextSameLevel = -1;

        SimBody(int level, float x, float y, float radius, boolean influenced) {
            this.level = level;
            this.x = x;
            this.y = y;
            this.radius = radius;
            this.influenced = influenced;
        }
    }

    private static final class AiSimulation {
        final ArrayList<SimBody> state = new ArrayList<>();
        final ArrayList<SimBody> storage = new ArrayList<>();
        final int[] firstByLevel = new int[ThemeData.LEVEL_COUNT];
        int used;
        float score;
        int highestCreated;

        void reset() { state.clear(); used = 0; }
        void indexLevels() {
            java.util.Arrays.fill(firstByLevel, -1);
            for (int i = state.size() - 1; i >= 0; i--) {
                SimBody body = state.get(i);
                body.nextSameLevel = firstByLevel[body.level];
                firstByLevel[body.level] = i;
            }
        }
        SimBody body(int level, float x, float y, float radius, boolean influenced) {
            if (used == storage.size()) storage.add(new SimBody(level, x, y, radius, influenced));
            SimBody body = storage.get(used++);
            body.level = level;
            body.x = x;
            body.y = y;
            body.radius = radius;
            body.influenced = influenced;
            return body;
        }
    }

    // 第二层的结果在本次评分后即消费完，可复用同一批对象；第一层保留候选各自独立。
    private final AiSimulation futureSimulation = new AiSimulation();
    private final float[] aiBestGapScratch = new float[ThemeData.LEVEL_COUNT];

    /**
     * 强力观赏 AI：第一层广泛枚举落点，保留最优候选后再做第二层期望搜索。
     * 随机模式只使用公开的生成概率；可视模式才使用界面已经公开的下一枚信息。
     */
    float chooseAiDropX(int level) {
        return chooseAiDropX(level, -1, false);
    }

    float chooseAiDropX(int level, int nextLevel, boolean nextKnown) {
        int safeLevel = Math.max(0, Math.min(ThemeData.MAX_SPAWN_LEVEL, level));
        ArrayList<SimBody> base = currentAiState();
        int population = base.size();
        int grid = population >= 50 ? (nextKnown ? 23 : 21)
                : population >= 34 ? (nextKnown ? 31 : 27)
                : (nextKnown ? 43 : 37);
        float[] candidates = new float[population >= 34 ? 160 : (nextKnown ? 224 : 192)];
        int count = fillAiCandidates(base, safeLevel, candidates, grid, true);
        if (count <= 0) return (left + right) * 0.5f;

        // 多保留一个近优落点进入第二层，降低局部最优和边缘堆积的概率。
        final int keepLimit = population >= 50 ? 4 : population >= 34 ? 6
                : (nextKnown ? 10 : 8);
        final int keep = Math.min(keepLimit, count);
        float[] topScores = new float[keep];
        float[] topX = new float[keep];
        AiSimulation[] topSimulations = new AiSimulation[keep];
        for (int i = 0; i < keep; i++) topScores[i] = -Float.MAX_VALUE;

        AiSimulation candidateBuffer = new AiSimulation();
        for (int i = 0; i < count; i++) {
            checkAiCancelled();
            float x = candidates[i];
            AiSimulation simulation = simulateAiDrop(base, safeLevel, x, true, candidateBuffer);
            float value = simulation.score;
            value -= Math.abs(x - (left + right) * 0.5f) / worldWidth * 0.012f;
            for (int slot = 0; slot < keep; slot++) {
                if (value <= topScores[slot]) continue;
                AiSimulation reusable = topSimulations[keep - 1];
                for (int move = keep - 1; move > slot; move--) {
                    topScores[move] = topScores[move - 1];
                    topX[move] = topX[move - 1];
                    topSimulations[move] = topSimulations[move - 1];
                }
                topScores[slot] = value;
                topX[slot] = x;
                topSimulations[slot] = simulation;
                candidateBuffer = reusable == null ? new AiSimulation() : reusable;
                break;
            }
        }

        float bestX = topX[0];
        float[] baseCombinedValues = new float[keep];
        float[] informationValues = new float[keep];
        float[] visibleTieBreak = new float[keep];
        float bestBaseCombined = -Float.MAX_VALUE;
        float radius = radiusFor(safeLevel);
        float minX = left + radius;
        float maxX = right - radius;

        for (int i = 0; i < keep; i++) {
            AiSimulation first = topSimulations[i];
            if (first == null) continue;
            // 与真实生成表严格一致：27% / 23% / 20% / 17% / 13%。
            float expectedFuture = bestAiFuture(first.state, 0) * 0.27f
                    + bestAiFuture(first.state, 1) * 0.23f
                    + bestAiFuture(first.state, 2) * 0.20f
                    + bestAiFuture(first.state, 3) * 0.17f
                    + bestAiFuture(first.state, ThemeData.MAX_SPAWN_LEVEL) * 0.13f;
            float baseCombined = topScores[i] + expectedFuture * 0.10f;
            baseCombinedValues[i] = baseCombined;
            bestBaseCombined = Math.max(bestBaseCombined, baseCombined);

            if (nextKnown) {
                int safeNext = Math.max(0, Math.min(ThemeData.MAX_SPAWN_LEVEL, nextLevel));
                float knownFuture = bestAiFutureAdvanced(first.state, safeNext);
                informationValues[i] = clamp(knownFuture - expectedFuture, -560f, 780f);

                // 只给可视模式增加小幅容错与长期结构判断，避免改变随机模式已验证的稳定性。
                float jitter = worldWidth * 0.008f;
                float leftScore = simulateAiDrop(base, safeLevel,
                        clamp(topX[i] - jitter, minX, maxX), false).score;
                float rightScore = simulateAiDrop(base, safeLevel,
                        clamp(topX[i] + jitter, minX, maxX), false).score;
                float robustnessPenalty = Math.max(0f,
                        topScores[i] - Math.min(topScores[i], Math.min(leftScore, rightScore)));
                visibleTieBreak[i] = aiContinuationPotential(first.state) * 0.016f
                        - robustnessPenalty * 0.015f;
            }
        }

        float bestValue = -Float.MAX_VALUE;
        for (int i = 0; i < keep; i++) {
            if (topSimulations[i] == null) continue;
            float combined = baseCombinedValues[i];
            if (nextKnown) {
                // 下一枚只在当前实力接近的方案中发挥更强作用，不用未来收益换取明显的当前危险。
                if (combined < bestBaseCombined - 24f) continue;
                combined += informationValues[i] * 0.10f + visibleTieBreak[i];
            }
            if (combined > bestValue) {
                bestValue = combined;
                bestX = topX[i];
            }
        }

        return clamp(bestX, minX, maxX);
    }

    private ArrayList<SimBody> currentAiState() {
        ArrayList<SimBody> result = new ArrayList<>();
        for (Body body : bodies) {
            if (!body.beingAbsorbed) {
                result.add(new SimBody(body.level, body.x, body.y, body.radius, false));
            }
        }
        return result;
    }

    private float bestAiFuture(ArrayList<SimBody> state, int level) {
        int grid = state.size() >= 50 ? 8 : state.size() >= 34 ? 11 : 15;
        int count = fillAiCandidates(state, level, aiFutureCandidateScratch, grid, false);
        float best = -Float.MAX_VALUE;
        for (int i = 0; i < count; i++) {
            checkAiCancelled();
            AiSimulation future = simulateAiDrop(
                    state, level, aiFutureCandidateScratch[i], false);
            if (future.score > best) best = future.score;
        }
        return best == -Float.MAX_VALUE ? 0f : best;
    }

    private float bestAiFutureAdvanced(ArrayList<SimBody> state, int level) {
        int grid = state.size() >= 50 ? 10 : state.size() >= 34 ? 14 : 19;
        int count = fillAiCandidates(state, level, aiFutureCandidateScratch, grid, false);
        float best = -Float.MAX_VALUE;
        for (int i = 0; i < count; i++) {
            checkAiCancelled();
            AiSimulation future = simulateAiDrop(
                    state, level, aiFutureCandidateScratch[i], false);
            float value = future.score + aiContinuationPotential(future.state) * 0.035f;
            if (value > best) best = value;
        }
        return best == -Float.MAX_VALUE ? 0f : best;
    }

    /**
     * 便宜的长期结构估值：奖励多条接近可合成的链，惩罚低级物体悬在高处。
     * 仅用于可视模式的近似最优方案取舍，不额外展开完整第三层。
     */
    private float aiContinuationPotential(ArrayList<SimBody> state) {
        float value = 0f;
        float[] bestGap = aiBestGapScratch;
        for (int i = 0; i < bestGap.length; i++) bestGap[i] = Float.MAX_VALUE;
        for (int i = 0; i < state.size(); i++) {
            SimBody a = state.get(i);
            float topEdge = a.y - a.radius;
            if (a.level <= 2 && topEdge < warningLine + worldWidth * 0.10f) {
                value -= 95f + (warningLine + worldWidth * 0.10f - topEdge) / worldWidth * 420f;
            }
            for (int j = a.nextSameLevel; j >= 0; j = state.get(j).nextSameLevel) {
                SimBody b = state.get(j);
                float dx = b.x - a.x;
                float dy = b.y - a.y;
                float gap = (float) Math.sqrt(dx * dx + dy * dy) - a.radius - b.radius;
                bestGap[a.level] = Math.min(bestGap[a.level], gap);
            }
        }
        for (int level = 0; level < bestGap.length - 1; level++) {
            if (bestGap[level] == Float.MAX_VALUE) continue;
            float reach = worldWidth * (0.12f + level * 0.007f);
            if (bestGap[level] < reach) {
                value += (1f - Math.max(0f, bestGap[level]) / reach)
                        * (70f + level * level * 11f);
            }
        }
        return value;
    }

    private int fillAiCandidates(ArrayList<SimBody> state, int level, float[] values,
                                 int grid, boolean detailed) {
        float radius = radiusFor(level);
        float minX = left + radius;
        float maxX = right - radius;
        if (maxX <= minX) {
            values[0] = (left + right) * 0.5f;
            return 1;
        }

        int count = 0;
        for (int i = 0; i < grid; i++) {
            count = addAiCandidate(values, count,
                    minX + (maxX - minX) * i / Math.max(1f, grid - 1f), minX, maxX);
        }
        count = addAiCandidate(values, count, (minX + maxX) * 0.5f, minX, maxX);
        for (int bodyIndex = 0; bodyIndex < state.size(); bodyIndex++) {
            SimBody body = state.get(bodyIndex);
            float contact = body.radius + radius;
            count = addAiCandidate(values, count, body.x, minX, maxX);
            if (body.level == level || detailed) {
                count = addAiCandidate(values, count, body.x - contact * 0.12f, minX, maxX);
                count = addAiCandidate(values, count, body.x + contact * 0.12f, minX, maxX);
            }
            if (detailed) {
                count = addAiCandidate(values, count, body.x - contact * 0.70f, minX, maxX);
                count = addAiCandidate(values, count, body.x + contact * 0.70f, minX, maxX);
            }
        }
        return count;
    }

    private int addAiCandidate(float[] values, int count, float value, float min, float max) {
        if (count >= values.length) return count;
        float clamped = clamp(value, min, max);
        float tolerance = worldWidth * 0.0036f;
        for (int i = 0; i < count; i++) {
            if (Math.abs(values[i] - clamped) <= tolerance) return count;
        }
        values[count] = clamped;
        return count + 1;
    }

    private AiSimulation simulateAiDrop(ArrayList<SimBody> source, int level, float x,
                                        boolean detailed) {
        return simulateAiDrop(source, level, x, detailed,
                detailed ? new AiSimulation() : futureSimulation);
    }

    private AiSimulation simulateAiDrop(ArrayList<SimBody> source, int level, float x,
                                        boolean detailed, AiSimulation result) {
        checkAiCancelled();
        result.reset();
        ArrayList<SimBody> sim = result.state;
        for (int bodyIndex = 0; bodyIndex < source.size(); bodyIndex++) {
            SimBody body = source.get(bodyIndex);
            // 每一层搜索只允许新投放物体引发的连锁，避免旧物体无缘无故自行合成。
            sim.add(result.body(body.level, body.x, body.y, body.radius, false));
        }

        float radius = radiusFor(level);
        float y = aiLandingY(sim, x, radius);
        sim.add(result.body(level, x, y, radius, true));

        float value = 0f;
        float originalTop = y - radius;
        value += (y - top) / Math.max(1f, bottom - top) * 170f;
        if (originalTop < warningLine) {
            value -= 2700f + (warningLine - originalTop) / worldWidth * 7600f;
        } else {
            value += Math.min(125f, (originalTop - warningLine) / worldWidth * 310f);
        }

        int chain = 0;
        int highestCreated = level;
        // 每层始终只有一个 influenced 物体：新投放球或它合成后的后继。
        // 按原 i/j 顺序检查它与其余球，避免每个候选重复扫描所有旧球对。
        int influencedIndex = sim.size() - 1;
        while (chain < 14) {
            int bestI = -1;
            int bestJ = -1;
            float bestTouch = -Float.MAX_VALUE;
            SimBody focus = sim.get(influencedIndex);
            if (focus.level >= ThemeData.LEVEL_COUNT - 1) break;
            for (int other = 0; other < sim.size(); other++) {
                if (other == influencedIndex) continue;
                SimBody neighbour = sim.get(other);
                if (focus.level != neighbour.level) continue;
                float dx = neighbour.x - focus.x;
                float dy = neighbour.y - focus.y;
                float sum = focus.radius + neighbour.radius;
                float reach = sum * 1.047f;
                if (Math.abs(dx) > reach || Math.abs(dy) > reach) continue;
                float dist = (float) Math.sqrt(Math.max(0.0001f, dx * dx + dy * dy));
                float touch = reach - dist;
                if (touch >= 0f && touch > bestTouch) {
                    bestTouch = touch;
                    bestI = Math.min(other, influencedIndex);
                    bestJ = Math.max(other, influencedIndex);
                }
            }
            if (bestI < 0) break;

            SimBody a = sim.get(bestI);
            SimBody b = sim.get(bestJ);
            int newLevel = a.level + 1;
            float mergedRadius = radiusFor(newLevel);
            float mergedX = clamp((a.x + b.x) * 0.5f,
                    left + mergedRadius, right - mergedRadius);
            boolean influenced = a.influenced || b.influenced;
            sim.remove(Math.max(bestI, bestJ));
            sim.remove(Math.min(bestI, bestJ));
            float mergedY = aiLandingY(sim, mergedX, mergedRadius);
            sim.add(result.body(newLevel, mergedX, mergedY, mergedRadius, influenced));
            influencedIndex = sim.size() - 1;
            chain++;
            highestCreated = Math.max(highestCreated, newLevel);
            value += ThemeData.SCORE_VALUES[newLevel] * (24f + newLevel * 3.8f);
            value += chain * chain * 29f;
            if (newLevel >= 8) value += 620f + newLevel * 205f;
        }

        // 同级索引保留原有 i/j 累加顺序，评分结果不变，只跳过无关等级。
        result.indexLevels();
        float nearestSame = Float.MAX_VALUE;
        float weightedCenter = 0f;
        float totalWeight = 0f;
        for (int i = 0; i < sim.size(); i++) {
            SimBody a = sim.get(i);
            float topEdge = a.y - a.radius;
            float weight = 1f + a.level * a.level * 0.34f;
            weightedCenter += a.x * weight;
            totalWeight += weight;
            if (topEdge < warningLine) {
                value -= 760f + (warningLine - topEdge) / worldWidth * 2700f;
            }
            for (int j = a.nextSameLevel; j >= 0; j = sim.get(j).nextSameLevel) {
                SimBody b = sim.get(j);
                float dx = b.x - a.x;
                float dy = b.y - a.y;
                float gap = (float) Math.sqrt(dx * dx + dy * dy) - a.radius - b.radius;
                nearestSame = Math.min(nearestSame, gap);
                float reach = worldWidth * (0.115f + a.level * 0.0065f);
                if (gap < reach) {
                    value += (1f - Math.max(0f, gap) / reach) * (40f + a.level * 27f);
                }
            }
        }
        if (nearestSame < Float.MAX_VALUE) {
            value += Math.max(0f, worldWidth * 0.085f - nearestSame) / worldWidth * 105f;
        }

        float mean = 0f;
        float meanSq = 0f;
        float maxHeight = 0f;
        int samples = detailed ? 21 : 13;
        for (int i = 0; i < samples; i++) {
            float sx = left + worldWidth * (i + 0.5f) / samples;
            float surface = bottom;
            for (int bodyIndex = 0; bodyIndex < sim.size(); bodyIndex++) {
            SimBody body = sim.get(bodyIndex);
                float dx = Math.abs(sx - body.x);
                if (dx < body.radius) {
                    float cap = (float) Math.sqrt(Math.max(0f,
                            body.radius * body.radius - dx * dx));
                    surface = Math.min(surface, body.y - cap);
                }
            }
            float normalized = (bottom - surface) / Math.max(1f, bottom - top);
            mean += normalized;
            meanSq += normalized * normalized;
            maxHeight = Math.max(maxHeight, normalized);
        }
        mean /= samples;
        meanSq /= samples;
        float roughness = Math.max(0f, meanSq - mean * mean);
        value -= roughness * (detailed ? 1920f : 1450f);
        value -= mean * mean * 345f;
        value -= maxHeight * maxHeight * 115f;

        if (totalWeight > 0f) {
            float center = weightedCenter / totalWeight;
            value -= Math.abs(center - (left + right) * 0.5f) / worldWidth * 38f;
        }

        // 让高等级物体逐渐向右侧、低等级物体偏左侧，减少交叉封路；危险时减弱分区偏好。
        float target = left + worldWidth * (0.16f + 0.68f
                * highestCreated / (ThemeData.LEVEL_COUNT - 1f));
        float dangerScale = originalTop < warningLine + worldWidth * 0.12f ? 0.35f : 1f;
        value -= Math.abs(x - target) / worldWidth * (21f + level * 2.8f) * dangerScale;
        result.score = value;
        result.highestCreated = highestCreated;
        return result;
    }

    private float aiLandingY(ArrayList<SimBody> sim, float x, float radius) {
        float y = bottom - radius;
        for (int bodyIndex = 0; bodyIndex < sim.size(); bodyIndex++) {
            SimBody body = sim.get(bodyIndex);
            float dx = Math.abs(x - body.x);
            float sum = radius + body.radius;
            if (dx >= sum) continue;
            float vertical = (float) Math.sqrt(Math.max(0f, sum * sum - dx * dx));
            float contactY = body.y - vertical;
            if (contactY < y) y = contactY;
        }
        return y;
    }

    private static float massFor(Body body) {
        body.refreshMass();
        return body.cachedMass;
    }

    private static float inverseMass(Body body) {
        body.refreshMass();
        return body.cachedInverseMass;
    }

    private static float inverseInertia(Body body) {
        body.refreshMass();
        return body.cachedInverseInertia;
    }

    private static float wrapAngle(float angle) {
        angle = finite(angle, 0f);
        float twoPi = (float) (Math.PI * 2.0);
        if (angle > twoPi || angle < -twoPi) angle %= twoPi;
        if (angle > Math.PI) angle -= twoPi;
        if (angle < -Math.PI) angle += twoPi;
        return angle;
    }

    private static float finite(float value, float fallback) {
        return Float.isNaN(value) || Float.isInfinite(value) ? fallback : value;
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, finite(value, min)));
    }

    private static float lerp(float a, float b, float t) {
        return a + (b - a) * t;
    }
}
''',

    # app/src/main/java/com/qili/wondermerge/GameAudio.java
    'app/src/main/java/com/qili/wondermerge/GameAudio.java': r'''package com.qili.wondermerge;

import android.content.Context;
import android.content.res.AssetFileDescriptor;
import android.media.AudioAttributes;
import android.media.SoundPool;
import android.os.SystemClock;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

/**
 * 无外部素材依赖的游戏音效器。
 * 构建时生成 PCM，手机启动仅异步加载并复用 SoundPool。
 */
final class GameAudio {
    private static final int SAMPLE_RATE = 44_100;
    private static final int MAX_STREAMS = 10;

    private interface SampleFactory {
        short[] create();
    }

    private static final class PendingSound {
        final float volume;
        final float rate;
        final int priority;
        final long createdAt = SystemClock.uptimeMillis();

        PendingSound(float volume, float rate, int priority) {
            this.volume = volume;
            this.rate = rate;
            this.priority = priority;
        }
    }

    private final Set<Integer> loadedSounds = Collections.newSetFromMap(
            new ConcurrentHashMap<Integer, Boolean>());
    private final ConcurrentHashMap<Integer, PendingSound> pendingSounds =
            new ConcurrentHashMap<>();
    private final SoundPool soundPool;
    private final int dropSound;
    private final int impactSound;
    private final int mergeSound;
    private final int jellyImpactSound;
    private final int jellyMergeSound;
    private final int planetDropSound;
    private final int planetImpactSound;
    private final int planetMergeSound;
    private final int waterDropSound;
    private final int waterImpactSound;
    private final int waterBubbleSound;
    private final int gameOverSound;
    private long lastImpactTime;
    private boolean mergeSoundsEnabled = true;
    private boolean dropSoundsEnabled = true;
    private volatile boolean released;
    private volatile boolean paused;
    private final int[] activeStreams = new int[MAX_STREAMS];
    private int streamCursor;

    private void playLoaded(SoundPool pool, int sampleId, float volume, int priority, float rate) {
        int stream = pool.play(sampleId, volume, volume, priority, 0, rate);
        if (stream != 0) {
            activeStreams[streamCursor] = stream;
            streamCursor = (streamCursor + 1) % MAX_STREAMS;
        }
    }

    GameAudio(Context context) {
        SoundPool pool = null;
        int drop = 0;
        int impact = 0;
        int merge = 0;
        int jellyImpact = 0;
        int jellyMerge = 0;
        int planetDrop = 0;
        int planetImpact = 0;
        int planetMerge = 0;
        int waterDrop = 0;
        int waterImpact = 0;
        int waterBubble = 0;
        int gameOver = 0;
        try {
            AudioAttributes attributes = new AudioAttributes.Builder()
                    .setUsage(AudioAttributes.USAGE_GAME)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .build();
            pool = new SoundPool.Builder()
                    .setMaxStreams(MAX_STREAMS)
                    .setAudioAttributes(attributes)
                    .build();
            pool.setOnLoadCompleteListener((soundPool, sampleId, status) -> {
                synchronized (GameAudio.this) {
                    if (released || status != 0) {
                        pendingSounds.remove(sampleId);
                        return;
                    }
                    loadedSounds.add(sampleId);
                    PendingSound pending = pendingSounds.remove(sampleId);
                    if (pending != null && !released && !paused
                            && SystemClock.uptimeMillis() - pending.createdAt <= 180L) {
                        playLoaded(soundPool, sampleId, pending.volume, pending.priority, pending.rate);
                    }
                }
            });

            // PCM 已在构建时由同一份合成算法生成；手机启动只异步加载，不再合成/写磁盘。
            drop = load(pool, context, "drop.wav", GameAudio::synthDrop);
            impact = load(pool, context, "impact_crisp.wav", GameAudio::synthImpact);
            merge = load(pool, context, "merge_crisp.wav", GameAudio::synthMerge);
            jellyImpact = load(pool, context, "jelly_impact_soft.wav", GameAudio::synthJellyImpact);
            jellyMerge = load(pool, context, "jelly_merge_soft.wav", GameAudio::synthJellyMerge);
            planetDrop = load(pool, context, "planet_drop_hard.wav", GameAudio::synthPlanetDrop);
            planetImpact = load(pool, context, "planet_impact_hard.wav", GameAudio::synthPlanetImpact);
            planetMerge = load(pool, context, "planet_merge_orbit.wav", GameAudio::synthPlanetMerge);
            waterDrop = load(pool, context, "water_drop_plink_short.wav", GameAudio::synthWaterDrop);
            waterImpact = load(pool, context, "water_impact_splash_short.wav",
                    GameAudio::synthWaterImpact);
            waterBubble = load(pool, context, "water_merge_cave.wav", GameAudio::synthWaterBubble);
            gameOver = load(pool, context, "game_over.wav", GameAudio::synthGameOver);
        } catch (RuntimeException | IOException ignored) {
            if (pool != null) pool.release();
            released = true;
            pool = null;
            drop = 0;
            impact = 0;
            merge = 0;
            jellyImpact = 0;
            jellyMerge = 0;
            planetDrop = 0;
            planetImpact = 0;
            planetMerge = 0;
            waterDrop = 0;
            waterImpact = 0;
            waterBubble = 0;
            gameOver = 0;
        }
        soundPool = pool;
        dropSound = drop;
        impactSound = impact;
        mergeSound = merge;
        jellyImpactSound = jellyImpact;
        jellyMergeSound = jellyMerge;
        planetDropSound = planetDrop;
        planetImpactSound = planetImpact;
        planetMergeSound = planetMerge;
        waterDropSound = waterDrop;
        waterImpactSound = waterImpact;
        waterBubbleSound = waterBubble;
        gameOverSound = gameOver;
    }

    synchronized void setSoundEnabled(boolean mergeEnabled, boolean dropEnabled) {
        mergeSoundsEnabled = mergeEnabled;
        dropSoundsEnabled = dropEnabled;
        // 设置变化时丢弃尚未加载完成的旧请求，避免关音效后又补播一次。
        pendingSounds.clear();
    }

    void playDrop(ThemeData.ThemeKind theme) {
        if (!dropSoundsEnabled) return;
        // 坠落与碰撞使用同一套主题音色，但不经过碰撞限频器，确保每次投放都能听见。
        if (theme == ThemeData.ThemeKind.JELLYFISH) {
            play(jellyImpactSound, 0.22f, 0.95f);
        } else if (theme == ThemeData.ThemeKind.PLANET) {
            play(planetImpactSound, 0.23f, 1.02f);
        } else if (theme == ThemeData.ThemeKind.FOOD) {
            play(impactSound, 0.23f, 1.12f);
        } else if (theme == ThemeData.ThemeKind.BACTERIA) {
            play(jellyImpactSound, 0.20f, 1.16f);
        } else if (theme == ThemeData.ThemeKind.WATER) {
            play(waterImpactSound, 0.25f, 1.08f);
        } else {
            play(impactSound, 0.23f, 1.03f);
        }
    }

    void playImpact(float strength, ThemeData.ThemeKind theme) {
        if (!dropSoundsEnabled) return;
        float s = clamp(strength, 0f, 1f);
        if (s < 0.16f) return;
        long now = SystemClock.uptimeMillis();
        long minimumGap = theme == ThemeData.ThemeKind.JELLYFISH ? 300L
                : (theme == ThemeData.ThemeKind.PLANET ? 272L
                : (theme == ThemeData.ThemeKind.BACTERIA ? 320L
                : (theme == ThemeData.ThemeKind.WATER ? 250L : 260L)));
        if (now - lastImpactTime < minimumGap) return;
        lastImpactTime = now;
        if (theme == ThemeData.ThemeKind.JELLYFISH) {
            // 水母采用偏柔软、带水感的“噗”声；共同限频后不会在拥挤时连成一片。
            play(jellyImpactSound, 0.16f + s * 0.24f, 0.90f + s * 0.08f);
        } else if (theme == ThemeData.ThemeKind.PLANET) {
            // 星球使用低频轨道“咚”与轻微金属边缘，和水果/水母明显区分。
            play(planetImpactSound, 0.18f + s * 0.28f, 0.98f + s * 0.10f);
        } else if (theme == ThemeData.ThemeKind.FOOD) {
            play(impactSound, 0.16f + s * 0.26f, 1.08f + s * 0.10f);
        } else if (theme == ThemeData.ThemeKind.BACTERIA) {
            play(jellyImpactSound, 0.13f + s * 0.20f, 1.12f + s * 0.08f);
        } else if (theme == ThemeData.ThemeKind.WATER) {
            play(waterImpactSound, 0.15f + s * 0.24f, 0.98f + s * 0.16f);
        } else {
            play(impactSound, 0.18f + s * 0.29f, 0.98f + s * 0.10f);
        }
    }

    void playMerge(int level, ThemeData.ThemeKind theme) {
        if (!mergeSoundsEnabled) return;
        float normalized = clamp(level / 10f, 0f, 1f);
        if (theme == ThemeData.ThemeKind.JELLYFISH) {
            playImportant(jellyMergeSound, 0.43f + normalized * 0.11f,
                    Math.min(1.20f, 0.91f + level * 0.028f));
        } else if (theme == ThemeData.ThemeKind.PLANET) {
            playImportant(planetMergeSound, 0.40f + normalized * 0.14f,
                    Math.min(1.26f, 0.90f + level * 0.032f));
        } else if (theme == ThemeData.ThemeKind.FOOD) {
            playImportant(mergeSound, 0.44f + normalized * 0.13f,
                    Math.min(1.42f, 1.05f + level * 0.034f));
        } else if (theme == ThemeData.ThemeKind.BACTERIA) {
            playImportant(jellyMergeSound, 0.34f + normalized * 0.12f,
                    Math.min(1.32f, 1.04f + level * 0.025f));
        } else if (theme == ThemeData.ThemeKind.WATER) {
            playImportant(waterBubbleSound, 0.43f + normalized * 0.14f,
                    Math.min(1.27f, 0.91f + level * 0.029f));
        } else {
            playImportant(mergeSound, 0.46f + normalized * 0.14f,
                    Math.min(1.38f, 0.96f + level * 0.038f));
        }
    }

    void playDivision() {
        if (!mergeSoundsEnabled) return;
        playImportant(jellyMergeSound, 0.28f, 1.26f);
    }

    void playBlessingAward() {
        if (!mergeSoundsEnabled) return;
        playImportant(mergeSound, 0.56f, 1.34f);
    }

    void playBlessingUse() {
        if (!mergeSoundsEnabled) return;
        playImportant(dropSound, 0.38f, 1.42f);
    }

    void playGameOver() {
        if (!mergeSoundsEnabled && !dropSoundsEnabled) return;
        playCritical(gameOverSound, 0.48f, 0.96f);
    }

    synchronized void pause() {
        paused = true;
        pendingSounds.clear();
        if (soundPool != null && !released) {
            for (int i = 0; i < activeStreams.length; i++) {
                if (activeStreams[i] != 0) soundPool.stop(activeStreams[i]);
                activeStreams[i] = 0;
            }
        }
    }

    synchronized void resume() {
        if (released) return;
        // 暂停时已停止旧提示音，恢复只接收新事件。
        paused = false;
    }

    synchronized void release() {
        if (released) return;
        released = true;
        pendingSounds.clear();
        if (soundPool != null) soundPool.release();
        loadedSounds.clear();
    }

    private void play(int soundId, float volume, float rate) {
        play(soundId, volume, rate, 1);
    }

    private void playImportant(int soundId, float volume, float rate) {
        play(soundId, volume, rate, 2);
    }

    private void playCritical(int soundId, float volume, float rate) {
        play(soundId, volume, rate, 3);
    }

    private synchronized void play(int soundId, float volume, float rate, int priority) {
        if (soundPool == null || soundId == 0 || released || paused) return;
        float safeVolume = clamp(volume, 0f, 1f);
        float safeRate = clamp(rate, 0.5f, 2f);
        if (!loadedSounds.contains(soundId)) {
            // 首次启动时若玩家很快开始游戏，保留每种音色的最后一次请求，加载后补播。
            PendingSound request = new PendingSound(safeVolume, safeRate, priority);
            pendingSounds.put(soundId, request);
            if (loadedSounds.contains(soundId) && pendingSounds.remove(soundId, request)
                    && !paused && !released) {
                playLoaded(soundPool, soundId, safeVolume, priority, safeRate);
            }
            return;
        }
        playLoaded(soundPool, soundId, safeVolume, priority, safeRate);
    }

    private static int load(SoundPool pool, Context context, String name, SampleFactory factory)
            throws IOException {
        try (AssetFileDescriptor asset = context.getAssets().openFd("sounds/" + name)) {
            return pool.load(asset.getFileDescriptor(), asset.getStartOffset(), asset.getLength(), 1);
        }
    }

    private static void writeWave(File file, short[] samples) throws IOException {
        int dataBytes = samples.length * 2;
        ByteBuffer buffer = ByteBuffer.allocate(44 + dataBytes).order(ByteOrder.LITTLE_ENDIAN);
        buffer.put("RIFF".getBytes(StandardCharsets.US_ASCII));
        buffer.putInt(36 + dataBytes);
        buffer.put("WAVE".getBytes(StandardCharsets.US_ASCII));
        buffer.put("fmt ".getBytes(StandardCharsets.US_ASCII));
        buffer.putInt(16);
        buffer.putShort((short) 1);
        buffer.putShort((short) 1);
        buffer.putInt(SAMPLE_RATE);
        buffer.putInt(SAMPLE_RATE * 2);
        buffer.putShort((short) 2);
        buffer.putShort((short) 16);
        buffer.put("data".getBytes(StandardCharsets.US_ASCII));
        buffer.putInt(dataBytes);
        for (short sample : samples) buffer.putShort(sample);
        try (FileOutputStream output = new FileOutputStream(file)) {
            output.write(buffer.array());
        }
    }

    private static short[] synthDrop() {
        int count = (int) (SAMPLE_RATE * 0.075f);
        short[] samples = new short[count];
        double phase = 0.0;
        int seed = 0x13579BDF;
        double smoothNoise = 0.0;
        for (int i = 0; i < count; i++) {
            double t = i / (double) SAMPLE_RATE;
            double frequency = 330.0 - 1550.0 * t;
            phase += Math.PI * 2.0 * Math.max(135.0, frequency) / SAMPLE_RATE;
            seed = seed * 1664525 + 1013904223;
            double noise = ((seed >>> 8) / (double) 0x00FFFFFF) * 2.0 - 1.0;
            smoothNoise = smoothNoise * 0.72 + noise * 0.28;
            double envelope = Math.exp(-46.0 * t) * Math.min(1.0, t * 900.0);
            double sample = (Math.sin(phase) * 0.72 + smoothNoise * 0.28) * envelope;
            samples[i] = toPcm(sample * 0.78);
        }
        return samples;
    }

    private static short[] synthImpact() {
        int count = (int) (SAMPLE_RATE * 0.082f);
        short[] samples = new short[count];
        double bodyPhase = 0.0;
        double clickPhase = 0.0;
        int seed = 0x2468ACE1;
        double previousNoise = 0.0;
        for (int i = 0; i < count; i++) {
            double t = i / (double) SAMPLE_RATE;
            double bodyFrequency = Math.max(148.0, 254.0 - 1120.0 * t);
            double clickFrequency = Math.max(920.0, 1860.0 - 9400.0 * t);
            bodyPhase += Math.PI * 2.0 * bodyFrequency / SAMPLE_RATE;
            clickPhase += Math.PI * 2.0 * clickFrequency / SAMPLE_RATE;
            seed = seed * 1103515245 + 12345;
            double noise = ((seed >>> 9) / (double) 0x007FFFFF) * 2.0 - 1.0;
            double highNoise = noise - previousNoise * 0.92;
            previousNoise = noise;
            double attack = Math.min(1.0, t * 2600.0);
            double click = Math.sin(clickPhase) * Math.exp(-72.0 * t);
            double body = Math.sin(bodyPhase) * Math.exp(-36.0 * t);
            double tick = highNoise * Math.exp(-118.0 * t);
            samples[i] = toPcm((click * 0.58 + body * 0.30 + tick * 0.16)
                    * attack * 0.90);
        }
        return samples;
    }

    private static short[] synthMerge() {
        int count = (int) (SAMPLE_RATE * 0.260f);
        short[] samples = new short[count];
        double phase1 = 0.0;
        double phase2 = 0.0;
        double phase3 = 0.0;
        double bodyPhase = 0.0;
        for (int i = 0; i < count; i++) {
            double t = i / (double) SAMPLE_RATE;
            phase1 += Math.PI * 2.0 * 660.0 / SAMPLE_RATE;
            phase2 += Math.PI * 2.0 * 990.0 / SAMPLE_RATE;
            phase3 += Math.PI * 2.0 * 1320.0 / SAMPLE_RATE;
            bodyPhase += Math.PI * 2.0 * 196.0 / SAMPLE_RATE;
            double delayed2 = t - 0.040;
            double delayed3 = t - 0.082;
            double envelope1 = Math.min(1.0, t * 1100.0) * Math.exp(-12.0 * t);
            double envelope2 = delayed2 > 0.0
                    ? Math.min(1.0, delayed2 * 1200.0) * Math.exp(-13.5 * delayed2) : 0.0;
            double envelope3 = delayed3 > 0.0
                    ? Math.min(1.0, delayed3 * 1300.0) * Math.exp(-15.0 * delayed3) : 0.0;
            double ping = Math.sin(phase1) * envelope1 * 0.48
                    + Math.sin(phase2) * envelope2 * 0.31
                    + Math.sin(phase3) * envelope3 * 0.22;
            double sparkle = Math.sin(phase3 * 1.5) * Math.exp(-32.0 * t) * 0.12;
            double body = Math.sin(bodyPhase) * Math.exp(-30.0 * t) * 0.11;
            samples[i] = toPcm((ping + sparkle + body) * 0.92);
        }
        return samples;
    }

    /** 柔和的凝胶碰撞：以低频下滑和轻微水波为主，不加入高频噪声。 */
    private static short[] synthJellyImpact() {
        int count = (int) (SAMPLE_RATE * 0.145f);
        short[] samples = new short[count];
        double bodyPhase = 0.0;
        double waterPhase = 0.0;
        for (int i = 0; i < count; i++) {
            double t = i / (double) SAMPLE_RATE;
            double bodyFrequency = 248.0 - 720.0 * t;
            double waterFrequency = 470.0 - 980.0 * t;
            bodyPhase += Math.PI * 2.0 * Math.max(142.0, bodyFrequency) / SAMPLE_RATE;
            waterPhase += Math.PI * 2.0 * Math.max(292.0, waterFrequency) / SAMPLE_RATE;
            double attack = Math.min(1.0, t * 420.0);
            double envelope = attack * Math.exp(-23.0 * t);
            double wobble = 0.82 + 0.18 * Math.sin(Math.PI * 2.0 * 13.0 * t);
            double sample = Math.sin(bodyPhase) * 0.67
                    + Math.sin(waterPhase) * 0.19
                    + Math.sin(bodyPhase * 0.5) * 0.10;
            samples[i] = toPcm(sample * envelope * wobble * 0.76);
        }
        return samples;
    }

    /** 水母合成音：圆润的上浮双音，起音较软，和水果/星球的清脆音区分开。 */
    private static short[] synthJellyMerge() {
        int count = (int) (SAMPLE_RATE * 0.330f);
        short[] samples = new short[count];
        double phase1 = 0.0;
        double phase2 = 0.0;
        for (int i = 0; i < count; i++) {
            double t = i / (double) SAMPLE_RATE;
            double progress = t / 0.330;
            double frequency1 = 318.0 + 122.0 * progress;
            double frequency2 = 472.0 + 156.0 * progress;
            phase1 += Math.PI * 2.0 * frequency1 / SAMPLE_RATE;
            phase2 += Math.PI * 2.0 * frequency2 / SAMPLE_RATE;
            double attack = Math.min(1.0, t * 95.0);
            double envelope = attack * Math.exp(-7.8 * t);
            double delayed = t - 0.072;
            double secondEnvelope = delayed > 0.0
                    ? Math.min(1.0, delayed * 80.0) * Math.exp(-10.0 * delayed) : 0.0;
            double sample = Math.sin(phase1) * envelope * 0.55
                    + Math.sin(phase2) * envelope * 0.18
                    + Math.sin(phase1 * 1.5) * secondEnvelope * 0.16;
            samples[i] = toPcm(sample * 0.72);
        }
        return samples;
    }

    /** 星球投放音：很短的硬质机械扣击，和真正落地声区分开。 */
    private static short[] synthPlanetDrop() {
        int count = (int) (SAMPLE_RATE * 0.060f);
        short[] samples = new short[count];
        double clickPhase = 0.0;
        double bodyPhase = 0.0;
        int seed = 0x6D2B79F5;
        double previous = 0.0;
        for (int i = 0; i < count; i++) {
            double t = i / (double) SAMPLE_RATE;
            double clickFrequency = Math.max(610.0, 1320.0 - 9400.0 * t);
            double bodyFrequency = Math.max(205.0, 315.0 - 1700.0 * t);
            clickPhase += Math.PI * 2.0 * clickFrequency / SAMPLE_RATE;
            bodyPhase += Math.PI * 2.0 * bodyFrequency / SAMPLE_RATE;
            seed = seed * 1664525 + 1013904223;
            double noise = ((seed >>> 8) / (double) 0x00FFFFFF) * 2.0 - 1.0;
            double edge = noise - previous * 0.86;
            previous = noise;
            double attack = Math.min(1.0, t * 3400.0);
            double click = Math.sin(clickPhase) * Math.exp(-78.0 * t) * 0.58;
            double body = Math.sin(bodyPhase) * Math.exp(-43.0 * t) * 0.34;
            double grit = edge * Math.exp(-105.0 * t) * 0.13;
            samples[i] = toPcm((click + body + grit) * attack * 0.92);
        }
        return samples;
    }

    /** 星球落地音：短促、结实的岩石/金属撞击，保留低频重量但不再软绵。 */
    private static short[] synthPlanetImpact() {
        int count = (int) (SAMPLE_RATE * 0.098f);
        short[] samples = new short[count];
        double bodyPhase = 0.0;
        double shellPhase = 0.0;
        int seed = 0x51A7D33;
        double previous = 0.0;
        for (int i = 0; i < count; i++) {
            double t = i / (double) SAMPLE_RATE;
            double bodyFrequency = Math.max(96.0, 218.0 - 1180.0 * t);
            double shellFrequency = Math.max(410.0, 790.0 - 4100.0 * t);
            bodyPhase += Math.PI * 2.0 * bodyFrequency / SAMPLE_RATE;
            shellPhase += Math.PI * 2.0 * shellFrequency / SAMPLE_RATE;
            seed = seed * 1103515245 + 12345;
            double noise = ((seed >>> 9) / (double) 0x007FFFFF) * 2.0 - 1.0;
            double edge = noise - previous * 0.90;
            previous = noise;
            double attack = Math.min(1.0, t * 2300.0);
            double body = Math.sin(bodyPhase) * Math.exp(-31.0 * t) * 0.56;
            double shell = Math.sin(shellPhase) * Math.exp(-54.0 * t) * 0.34;
            double grit = edge * Math.exp(-76.0 * t) * 0.15;
            samples[i] = toPcm((body + shell + grit) * attack * 0.94);
        }
        return samples;
    }

    /** 星球合成音：轻微升空的轨道和弦，尾部带一点宇宙感回响。 */
    private static short[] synthPlanetMerge() {
        int count = (int) (SAMPLE_RATE * 0.355f);
        short[] samples = new short[count];
        double phase1 = 0.0;
        double phase2 = 0.0;
        double phase3 = 0.0;
        for (int i = 0; i < count; i++) {
            double t = i / (double) SAMPLE_RATE;
            double progress = t / 0.355;
            double f1 = 208.0 + 84.0 * progress;
            double f2 = 312.0 + 96.0 * progress;
            double f3 = 468.0 + 136.0 * progress;
            phase1 += Math.PI * 2.0 * f1 / SAMPLE_RATE;
            phase2 += Math.PI * 2.0 * f2 / SAMPLE_RATE;
            phase3 += Math.PI * 2.0 * f3 / SAMPLE_RATE;
            double attack = Math.min(1.0, t * 120.0);
            double env1 = attack * Math.exp(-6.5 * t);
            double delayed = t - 0.060;
            double env2 = delayed > 0.0 ? Math.min(1.0, delayed * 120.0) * Math.exp(-8.0 * delayed) : 0.0;
            double shimmer = Math.sin(phase3) * env2 * 0.22;
            double sample = Math.sin(phase1) * env1 * 0.44
                    + Math.sin(phase2) * env1 * 0.24
                    + shimmer
                    + Math.sin(phase3 * 0.5) * Math.exp(-10.0 * t) * 0.10;
            samples[i] = toPcm(sample * 0.78);
        }
        return samples;
    }

    /** 水滴投放：短促明亮的“叮—滴”，去掉原先偏闷、拖尾过长的洞穴低频。 */
    private static short[] synthWaterDrop() {
        int count = (int) (SAMPLE_RATE * 0.145f);
        short[] samples = new short[count];
        double plinkPhase = 0.0;
        double beadPhase = 0.0;
        int seed = 0x41C6CE57;
        double previousNoise = 0.0;
        for (int i = 0; i < count; i++) {
            double t = i / (double) SAMPLE_RATE;
            double progress = Math.min(1.0, t / 0.145);
            double plinkFrequency = 1780.0 - 780.0 * progress;
            double beadFrequency = 610.0 - 145.0 * progress;
            plinkPhase += Math.PI * 2.0 * plinkFrequency / SAMPLE_RATE;
            beadPhase += Math.PI * 2.0 * beadFrequency / SAMPLE_RATE;
            seed = seed * 1664525 + 1013904223;
            double noise = ((seed >>> 8) / (double) 0x00FFFFFF) * 2.0 - 1.0;
            double edge = noise - previousNoise * 0.88;
            previousNoise = noise;
            double attack = Math.min(1.0, t * 2600.0);
            double brightEnvelope = attack * Math.exp(-47.0 * t);
            double beadEnvelope = attack * Math.exp(-25.0 * t);
            double plink = Math.sin(plinkPhase) * brightEnvelope * 0.58
                    + Math.sin(plinkPhase * 1.51) * brightEnvelope * 0.10;
            double bead = Math.sin(beadPhase) * beadEnvelope * 0.25;
            double splash = edge * attack * Math.exp(-95.0 * t) * 0.055;
            double tinyEchoTime = t - 0.046;
            double tinyEcho = tinyEchoTime > 0.0
                    ? Math.sin(Math.PI * 2.0 * 880.0 * tinyEchoTime + 0.38)
                    * Math.exp(-38.0 * tinyEchoTime) * 0.075 : 0.0;
            samples[i] = toPcm((plink + bead + splash + tinyEcho) * 0.86);
        }
        return samples;
    }

    /** 水滴碰撞：独立的短水花音，先有清亮触点，再迅速散成细小水花。 */
    private static short[] synthWaterImpact() {
        int count = (int) (SAMPLE_RATE * 0.125f);
        short[] samples = new short[count];
        double clickPhase = 0.0;
        double splashPhase = 0.0;
        int seed = 0x6B8B4567;
        double previousNoise = 0.0;
        for (int i = 0; i < count; i++) {
            double t = i / (double) SAMPLE_RATE;
            double progress = Math.min(1.0, t / 0.125);
            clickPhase += Math.PI * 2.0 * (1260.0 - 510.0 * progress) / SAMPLE_RATE;
            splashPhase += Math.PI * 2.0 * (760.0 + 250.0 * progress) / SAMPLE_RATE;
            seed = seed * 1103515245 + 12345;
            double noise = ((seed >>> 9) / (double) 0x007FFFFF) * 2.0 - 1.0;
            double highNoise = noise - previousNoise * 0.91;
            previousNoise = noise;
            double attack = Math.min(1.0, t * 3200.0);
            double clickEnvelope = attack * Math.exp(-55.0 * t);
            double splashEnvelope = attack * Math.exp(-31.0 * t);
            double click = Math.sin(clickPhase) * clickEnvelope * 0.42;
            double splashTone = Math.sin(splashPhase) * splashEnvelope * 0.20;
            double spray = highNoise * splashEnvelope * 0.20;
            samples[i] = toPcm((click + splashTone + spray) * 0.82);
        }
        return samples;
    }

    /** 水滴合成：较沉的水体汇合声托住清脆水滴，并保留更长但克制的洞穴回响。 */
    private static short[] synthWaterBubble() {
        int count = (int) (SAMPLE_RATE * 0.480f);
        short[] samples = new short[count];
        double dropPhase = 0.0;
        double bodyPhase = 0.0;
        double bubblePhase = 0.0;
        int seed = 0x2A9F37B1;
        double smoothNoise = 0.0;
        for (int i = 0; i < count; i++) {
            double t = i / (double) SAMPLE_RATE;
            double progress = Math.min(1.0, t / 0.480);
            double dropFrequency = 820.0 - 285.0 * Math.min(1.0, t / 0.18);
            double bodyFrequency = 148.0 - 29.0 * progress;
            double bubbleFrequency = 255.0 + 175.0 * progress * progress;
            dropPhase += Math.PI * 2.0 * dropFrequency / SAMPLE_RATE;
            bodyPhase += Math.PI * 2.0 * bodyFrequency / SAMPLE_RATE;
            bubblePhase += Math.PI * 2.0 * bubbleFrequency / SAMPLE_RATE;

            seed = seed * 1103515245 + 12345;
            double noise = ((seed >>> 9) / (double) 0x007FFFFF) * 2.0 - 1.0;
            smoothNoise = smoothNoise * 0.86 + noise * 0.14;

            double attack = Math.min(1.0, t * 520.0);
            double clearEnvelope = attack * Math.exp(-13.0 * t);
            double bodyEnvelope = attack * Math.exp(-7.0 * t);
            double delayedPlink = t - 0.052;
            double plinkEnvelope = delayedPlink > 0.0
                    ? Math.min(1.0, delayedPlink * 760.0)
                    * Math.exp(-22.0 * delayedPlink) : 0.0;
            double clear = Math.sin(dropPhase) * clearEnvelope * 0.36
                    + Math.sin(dropPhase * 1.57) * plinkEnvelope * 0.12;
            double body = Math.sin(bodyPhase) * bodyEnvelope * 0.38;
            double gurgle = Math.sin(bubblePhase)
                    * bodyEnvelope * (0.82 + 0.18 * Math.sin(t * Math.PI * 17.0)) * 0.15;

            double delayed1 = t - 0.105;
            double echo1 = delayed1 > 0.0
                    ? Math.sin(Math.PI * 2.0 * 430.0 * delayed1 + 0.45)
                    * Math.min(1.0, delayed1 * 520.0) * Math.exp(-8.8 * delayed1) * 0.13
                    : 0.0;
            double delayed2 = t - 0.218;
            double echo2 = delayed2 > 0.0
                    ? Math.sin(Math.PI * 2.0 * 286.0 * delayed2 + 0.88)
                    * Math.min(1.0, delayed2 * 420.0) * Math.exp(-7.2 * delayed2) * 0.075
                    : 0.0;
            double splash = smoothNoise * attack * Math.exp(-29.0 * t) * 0.060;
            samples[i] = toPcm((clear + body + gurgle + echo1 + echo2 + splash) * 0.90);
        }
        return samples;
    }

    private static short[] synthGameOver() {
        int count = (int) (SAMPLE_RATE * 0.46f);
        short[] samples = new short[count];
        double phase = 0.0;
        for (int i = 0; i < count; i++) {
            double t = i / (double) SAMPLE_RATE;
            double progress = t / 0.46;
            double frequency = 255.0 - 142.0 * progress;
            phase += Math.PI * 2.0 * frequency / SAMPLE_RATE;
            double envelope = Math.min(1.0, t * 120.0) * Math.exp(-3.8 * t);
            double sample = (Math.sin(phase) * 0.72 + Math.sin(phase * 0.5) * 0.18) * envelope;
            samples[i] = toPcm(sample * 0.66);
        }
        return samples;
    }

    private static short toPcm(double value) {
        double softened = Math.tanh(value * 1.25) / Math.tanh(1.25);
        return (short) Math.round(clamp((float) softened, -1f, 1f) * 32767.0);
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }
}
''',

    # app/src/main/java/com/qili/wondermerge/OrbRenderer.java
    'app/src/main/java/com/qili/wondermerge/OrbRenderer.java': r'''package com.qili.wondermerge;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;

import android.os.SystemClock;
import android.util.LongSparseArray;

final class OrbRenderer {
    private static final int MAX_CACHE_ENTRIES = 72;
    private final long cacheBudget = Math.max(4L << 20,
            Math.min(24L << 20, Runtime.getRuntime().maxMemory() / 10L));
    private long cacheBytes;
    private long cacheRetryAfter;
    private static final int[] FOOD_SPRINKLE_COLORS = {
            Color.rgb(91, 201, 235), Color.rgb(255, 225, 64),
            Color.rgb(133, 225, 111), Color.rgb(255, 255, 255)
    };
    private static final int[] FRY_HEIGHTS = {58, 78, 66, 86, 72, 61};
    private static final int[] PIZZA_TOPPING_COLORS = {
            Color.rgb(190, 53, 47), Color.rgb(70, 145, 62), Color.rgb(115, 67, 45)
    };
    private static final float[] TETRAD_OFFSETS = {-0.24f, 0.24f};
    private static final int PUDDLE_POINT_COUNT = 32;
    private static final float[] PUDDLE_COS = new float[PUDDLE_POINT_COUNT];
    private static final float[] PUDDLE_SIN = new float[PUDDLE_POINT_COUNT];
    private static final float[] PUDDLE_COS_5 = new float[PUDDLE_POINT_COUNT];
    private static final float[] PUDDLE_SIN_5 = new float[PUDDLE_POINT_COUNT];
    private static final float[] PUDDLE_COS_9 = new float[PUDDLE_POINT_COUNT];
    private static final float[] PUDDLE_SIN_9 = new float[PUDDLE_POINT_COUNT];

    static {
        for (int i = 0; i < PUDDLE_POINT_COUNT; i++) {
            double angle = i * Math.PI * 2.0 / PUDDLE_POINT_COUNT;
            PUDDLE_COS[i] = (float) Math.cos(angle);
            PUDDLE_SIN[i] = (float) Math.sin(angle);
            PUDDLE_COS_5[i] = (float) Math.cos(angle * 5.0);
            PUDDLE_SIN_5[i] = (float) Math.sin(angle * 5.0);
            PUDDLE_COS_9[i] = (float) Math.cos(angle * 9.0);
            PUDDLE_SIN_9[i] = (float) Math.sin(angle * 9.0);
        }
    }

    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.DITHER_FLAG);
    private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.DITHER_FLAG);
    private final Paint bitmapPaint = new Paint(Paint.ANTI_ALIAS_FLAG
            | Paint.DITHER_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final Path path = new Path();
    private final RectF oval = new RectF();
    private final float[] pondX = new float[PUDDLE_POINT_COUNT];
    private final float[] pondY = new float[PUDDLE_POINT_COUNT];
    // 静态主体分层缓存，触手、触毛与水滩边缘保持动态。
    private float animationTime;
    private static final class CachedImage {
        final Bitmap bitmap;
        long lastUse;
        CachedImage(Bitmap bitmap, long lastUse) { this.bitmap = bitmap; this.lastUse = lastUse; }
    }
    // Android 原生 long 键容器，热路径不再为每次查询装箱创建 Long。
    private final LongSparseArray<CachedImage> orbCache = new LongSparseArray<>();
    private long cacheClock;

    OrbRenderer() {
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeJoin(Paint.Join.ROUND);
    }

    void setAnimationTime(float animationTime) {
        this.animationTime = animationTime;
    }

    void draw(Canvas canvas, ThemeData.ThemeKind theme, int level,
              float x, float y, float radius, float angle, int alpha, boolean preview) {
        if (radius <= 0f || Float.isNaN(radius) || Float.isInfinite(radius)) return;
        level = Math.max(0, Math.min(ThemeData.LEVEL_COUNT - 1, level));
        int safeAlpha = Math.max(0, Math.min(255, alpha));
        if (safeAlpha == 0) return;
        // Paint 会在大量绘制路径间复用；每颗球开始前显式复位，避免残留 alpha/filter。
        paint.setAlpha(255);
        stroke.setAlpha(255);
        bitmapPaint.setColorFilter(null);
        bitmapPaint.setAlpha(safeAlpha);
        canvas.save();
        canvas.translate(x, y);

        // 不再在球体底部额外绘制椭圆阴影；所有主题统一保持干净轮廓。
        canvas.rotate((float) Math.toDegrees(angle));
        if (theme == ThemeData.ThemeKind.JELLYFISH) {
            // 只校准视觉宽度：伞盖更贴近碰撞圆，触手仍保留自然留白。
            canvas.scale(level == 0 ? 1.38f : (level == 5 ? 1.23f : 1.14f),
                    level == 0 ? 1.20f : 1f);
        }
        if (theme == ThemeData.ThemeKind.BACTERIA) {
            float pulse = (float) Math.sin(animationTime * 1.45f + level * 0.72f) * 0.012f;
            canvas.scale(1f + pulse, 1f - pulse * 0.55f);
            drawBacteriaAppendages(canvas, level, radius, safeAlpha);
        } else if (theme == ThemeData.ThemeKind.WATER) {
            float wobble = (float) Math.sin(animationTime * 2.05f + level * 0.51f) * 0.009f;
            canvas.scale(1f + wobble * 0.55f, 1f - wobble);
        }
        if (theme == ThemeData.ThemeKind.JELLYFISH) {
            // 水母不能使用完全静止的位图缓存，否则触手永远停在同一帧。
            // 伞盖只做约 1% 的缓慢呼吸；触手相位加快，仍保持柔软而不变成机械抖动。
            // 小水母摆动更快，大水母更沉稳；各等级均比旧版更有生命感。
            float jellyPhase = animationTime * (1.70f - level * 0.045f)
                    + level * 0.61f;
            float breathe = (float) Math.sin(jellyPhase * 0.82f) * 0.010f;
            canvas.scale(1f + breathe, 1f - breathe * 0.72f);
            drawJellyfish(canvas, level, radius, safeAlpha, jellyPhase);
        } else if (theme == ThemeData.ThemeKind.PLANET && (level == 8 || level == 10)) {
            // 带环星球逐帧绘制，让星环独立于球体缓慢旋转；预览/主界面仍保持原来的横向静态星环样式。
            float savedAnimationTime = animationTime;
            if (preview) animationTime = 0f;
            drawPlanet(canvas, level, radius, safeAlpha);
            animationTime = savedAnimationTime;
        } else {
            Bitmap bitmap = obtainOrb(theme, level, radius);
            if (bitmap != null) {
                bitmapPaint.setAlpha(safeAlpha);
                float renderedRadius = Math.max(2, Math.round(radius * 2f)) * 0.5f;
                float fit = radius / renderedRadius;
                canvas.save();
                canvas.scale(fit, fit);
                canvas.drawBitmap(bitmap, -bitmap.getWidth() * 0.5f,
                        -bitmap.getHeight() * 0.5f, bitmapPaint);
                canvas.restore();
            } else {
                // 极端低内存设备仍可直接绘制，不因缓存申请失败而崩溃。
                resetArtPaints();
                drawOrbArt(canvas, theme, level, radius, safeAlpha);
            }
        }
        // 水纹独立叠在缓存主体之上，不烘焙进位图，也不逐帧重建渐变。
        if (theme == ThemeData.ThemeKind.WATER) {
            if (level == 4) drawAnimatedPuddleEdge(canvas, radius, safeAlpha);
            else if (level == 5) drawAnimatedPondRipples(canvas, radius, safeAlpha);
        }
        canvas.restore();
    }

    void clearCache() {
        // 缓存移除并不代表 RenderThread 已消费完显示列表，不可立即 recycle()。
        orbCache.clear();
        cacheBytes = 0L;
    }

    private Bitmap obtainOrb(ThemeData.ThemeKind theme, int level, float radius) {
        return obtainLayer(theme, level, radius, 0);
    }

    private Bitmap obtainLayer(ThemeData.ThemeKind theme, int level, float radius, int layer) {
        int safeLevel = Math.max(0, Math.min(10, level));
        int radiusKey = Math.max(2, Math.round(radius * 2f));
        long key = ((long) theme.ordinal() << 56) | ((long) safeLevel << 48)
                | ((long) layer << 40) | (radiusKey & 0xffffffffL);
        CachedImage cached = orbCache.get(key);
        if (cached != null) {
            cached.lastUse = ++cacheClock;
            return cached.bitmap;
        }
        if (SystemClock.uptimeMillis() < cacheRetryAfter) return null;
        float renderedRadius = radiusKey * 0.5f;
        // 保留原始绘制分辨率和完整外发光；按总字节数限制而非仅限制条目数量。
        float diameter = layer == 2 ? 2.10f : layer == 5 ? 2.24f
                : (layer == 1 || layer == 3) ? 2.44f : layer == 4 ? 2.90f
                : theme == ThemeData.ThemeKind.WATER ? 2.65f : 3.45f;
        int size = Math.max(8, (int) Math.ceil(renderedRadius * diameter) + 4);
        long bytes = (long) size * size * 4L;
        if (bytes > cacheBudget) return null;
        while ((cacheBytes + bytes > cacheBudget || orbCache.size() >= MAX_CACHE_ENTRIES)
                && orbCache.size() > 0) {
            int oldest = 0;
            for (int i = 1; i < orbCache.size(); i++) {
                if (orbCache.valueAt(i).lastUse < orbCache.valueAt(oldest).lastUse) oldest = i;
            }
            cacheBytes -= orbCache.valueAt(oldest).bitmap.getAllocationByteCount();
            orbCache.removeAt(oldest);
        }
        try {
            Bitmap bitmap = Bitmap.createBitmap(size, size, Bitmap.Config.ARGB_8888);
            Canvas cacheCanvas = new Canvas(bitmap);
            cacheCanvas.translate(size * 0.5f, size * 0.5f);
            resetArtPaints();
            drawLayer(cacheCanvas, theme, safeLevel, renderedRadius, 255, layer);
            orbCache.put(key, new CachedImage(bitmap, ++cacheClock));
            cacheBytes += bitmap.getAllocationByteCount();
            return bitmap;
        } catch (OutOfMemoryError error) {
            clearCache();
            cacheRetryAfter = SystemClock.uptimeMillis() + 5000L;
            return null;
        }
    }

    private void resetArtPaints() {
        paint.setStyle(Paint.Style.FILL);
        paint.setShader(null);
        paint.setAlpha(255);
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setShader(null);
        stroke.setAlpha(255);
        stroke.setPathEffect(null);
    }

    private void drawCachedLayer(Canvas canvas, ThemeData.ThemeKind theme,
                                 int level, float r, int alpha, int layer) {
        Bitmap bitmap = obtainLayer(theme, level, r, layer);
        if (bitmap == null) {
            resetArtPaints();
            drawLayer(canvas, theme, level, r, alpha, layer);
            return;
        }
        bitmapPaint.setAlpha(alpha);
        float renderedRadius = Math.max(2, Math.round(r * 2f)) * 0.5f;
        float scale = r / renderedRadius;
        canvas.save();
        canvas.scale(scale, scale);
        canvas.drawBitmap(bitmap, -bitmap.getWidth() * 0.5f,
                -bitmap.getHeight() * 0.5f, bitmapPaint);
        canvas.restore();
    }

    private void drawLayer(Canvas canvas, ThemeData.ThemeKind theme,
                           int level, float r, int alpha, int layer) {
        if (layer == 1) drawJellyGlow(canvas, level, r, alpha);
        else if (layer == 2) drawJellyBell(canvas, level, r, alpha);
        else if (layer == 3) drawPlanetCore(canvas, level, r, alpha);
        else if (layer == 4) drawSunAura(canvas, r, alpha);
        else if (layer == 5) drawPlanulaBody(canvas, r, alpha,
                ThemeData.primary(theme, level), ThemeData.secondary(theme, level));
        else drawOrbArt(canvas, theme, level, r, alpha);
    }

    private void drawOrbArt(Canvas canvas, ThemeData.ThemeKind theme,
                            int level, float radius, int alpha) {
        switch (theme) {
            case FRUIT:
                drawFruit(canvas, level, radius, alpha);
                break;
            case JELLYFISH:
                drawJellyfish(canvas, level, radius, alpha, 0f);
                break;
            case PLANET:
                drawPlanet(canvas, level, radius, alpha);
                break;
            case FOOD:
                drawFood(canvas, level, radius, alpha);
                break;
            case BACTERIA:
                drawBacterium(canvas, level, radius, alpha);
                break;
            case WATER:
                drawWaterDrop(canvas, level, radius, alpha);
                break;
        }
    }

    private void drawFruit(Canvas canvas, int level, float r, int alpha) {
        int primary = ThemeData.primary(ThemeData.ThemeKind.FRUIT, level);
        int secondary = ThemeData.secondary(ThemeData.ThemeKind.FRUIT, level);
        int light = mix(primary, Color.WHITE, 0.32f);
        boolean peachShape = level == 5;
        boolean dragonFruitShape = level == 8;
        paint.setStyle(Paint.Style.FILL);
        paint.setShader(new RadialGradient(-r * 0.36f, -r * 0.42f, r * 1.52f,
                new int[]{withAlpha(light, alpha), withAlpha(primary, alpha), withAlpha(secondary, alpha)},
                new float[]{0f, 0.45f, 1f}, Shader.TileMode.CLAMP));
        if (peachShape) {
            buildPeachShape(path, r);
            canvas.drawPath(path, paint);
        } else if (dragonFruitShape) {
            buildDragonFruitShape(path, r);
            canvas.drawPath(path, paint);
        } else {
            canvas.drawCircle(0f, 0f, r, paint);
        }
        paint.setShader(null);

        // 细腻的边缘反光和体积暗部。
        stroke.setStrokeWidth(Math.max(1.2f, r * 0.035f));
        stroke.setColor(withAlpha(mix(primary, Color.WHITE, 0.48f), (int) (alpha * 0.68f)));
        if (peachShape) {
            buildPeachShape(path, r * 0.965f);
            canvas.drawPath(path, stroke);
        } else if (dragonFruitShape) {
            buildDragonFruitShape(path, r * 0.965f);
            canvas.drawPath(path, stroke);
        } else {
            oval.set(-r * 0.93f, -r * 0.93f, r * 0.93f, r * 0.93f);
            canvas.drawArc(oval, 202f, 112f, false, stroke);
            stroke.setColor(withAlpha(Color.BLACK, (int) (alpha * 0.30f)));
            canvas.drawArc(oval, 18f, 120f, false, stroke);
        }

        canvas.save();
        if (peachShape) {
            buildPeachShape(path, r * 0.965f);
        } else if (dragonFruitShape) {
            buildDragonFruitShape(path, r * 0.965f);
        } else {
            path.reset();
            path.addCircle(0f, 0f, r * 0.965f, Path.Direction.CW);
        }
        canvas.clipPath(path);
        switch (level) {
            case 0:
                drawBlueberry(canvas, r, alpha);
                break;
            case 1:
                drawLimeSlice(canvas, r, alpha);
                break;
            case 2:
                drawGrape(canvas, r, alpha);
                break;
            case 3:
                drawCitrus(canvas, r, alpha, false);
                break;
            case 4:
                drawApple(canvas, r, alpha);
                break;
            case 5:
                drawPeach(canvas, r, alpha);
                break;
            case 6:
                drawCoconut(canvas, r, alpha);
                break;
            case 7:
                drawMelon(canvas, r, alpha);
                break;
            case 8:
                drawDragonFruit(canvas, r, alpha);
                break;
            case 9:
            case 10:
                drawWatermelon(canvas, r, alpha, level == 10);
                break;
            default:
                break;
        }
        canvas.restore();

        stroke.setStrokeWidth(Math.max(1.1f, r * 0.030f));
        stroke.setColor(withAlpha(mix(secondary, Color.BLACK, 0.20f),
                (int) (alpha * 0.58f)));
        if (peachShape) {
            buildPeachShape(path, r * 0.982f);
            canvas.drawPath(path, stroke);
        } else if (dragonFruitShape) {
            buildDragonFruitShape(path, r * 0.982f);
            canvas.drawPath(path, stroke);
        } else {
            canvas.drawCircle(0f, 0f, r * 0.982f, stroke);
        }

        // 顶部叶片或果蒂放在裁剪区之外。
        if (level == 2 || level == 4) {
            drawStemAndLeaf(canvas, r, alpha, level);
        } else if (level == 3) {
            drawOrangeStemAndLeaf(canvas, r, alpha);
        } else if (level == 10) {
            drawCrown(canvas, r, alpha);
        }

        paint.setShader(new RadialGradient(-r * 0.36f, -r * 0.48f, r * 0.46f,
                withAlpha(Color.WHITE, (int) (alpha * 0.72f)),
                withAlpha(Color.WHITE, 0), Shader.TileMode.CLAMP));
        if (peachShape) {
            canvas.save();
            buildPeachShape(path, r * 0.98f);
            canvas.clipPath(path);
            canvas.drawOval(-r * 0.65f, -r * 0.76f, r * 0.08f, -r * 0.12f, paint);
            canvas.restore();
        } else if (dragonFruitShape) {
            canvas.save();
            buildDragonFruitShape(path, r * 0.98f);
            canvas.clipPath(path);
            canvas.drawOval(-r * 0.55f, -r * 0.70f, r * 0.02f, -r * 0.17f, paint);
            canvas.restore();
        } else {
            canvas.drawOval(-r * 0.65f, -r * 0.76f, r * 0.08f, -r * 0.12f, paint);
        }
        paint.setShader(null);

        // 桃叶最后绘制，始终位于果体、高光和轮廓之前景，不再像夹在桃子后面。
        if (level == 5) drawPeachLeaf(canvas, r, alpha);
    }

    private void buildPeachShape(Path target, float r) {
        target.reset();
        // 顶部凹口更深，底部两侧鼓起并在中间形成更明显的“屁股弧度”，不再像纯圆球。
        target.moveTo(0f, -r * 0.89f);
        target.cubicTo(-r * 0.20f, -r * 1.04f, -r * 0.89f, -r * 0.71f,
                -r * 0.95f, -r * 0.04f);
        target.cubicTo(-r * 1.00f, r * 0.50f, -r * 0.54f, r * 0.83f,
                -r * 0.23f, r * 0.90f);
        target.cubicTo(-r * 0.10f, r * 0.95f, -r * 0.04f, r * 1.02f,
                0f, r * 0.90f);
        target.cubicTo(r * 0.04f, r * 1.02f, r * 0.10f, r * 0.95f,
                r * 0.23f, r * 0.90f);
        target.cubicTo(r * 0.55f, r * 0.83f, r * 0.99f, r * 0.50f,
                r * 0.94f, -r * 0.07f);
        target.cubicTo(r * 0.88f, -r * 0.71f, r * 0.19f, -r * 1.04f,
                0f, -r * 0.89f);
        target.close();
    }

    private void buildDragonFruitShape(Path target, float r) {
        target.reset();
        // 火龙果整体是略纵长的椭圆，顶部和底部稍尖，保持圆润而不做普通圆球。
        target.moveTo(0f, -r * 0.98f);
        target.cubicTo(-r * 0.48f, -r * 0.99f, -r * 0.91f, -r * 0.62f,
                -r * 0.94f, -r * 0.08f);
        target.cubicTo(-r * 0.98f, r * 0.48f, -r * 0.52f, r * 0.91f,
                0f, r * 0.98f);
        target.cubicTo(r * 0.52f, r * 0.91f, r * 0.98f, r * 0.48f,
                r * 0.94f, -r * 0.08f);
        target.cubicTo(r * 0.91f, -r * 0.62f, r * 0.48f, -r * 0.99f,
                0f, -r * 0.98f);
        target.close();
    }

    private void drawBlueberry(Canvas canvas, float r, int alpha) {
        // 蓝莓改用更纯净的宝蓝色系，去掉原先偏灰紫的观感。
        paint.setColor(withAlpha(Color.rgb(20, 48, 137), (int) (alpha * 0.94f)));
        path.reset();
        for (int i = 0; i < 10; i++) {
            double a = -Math.PI / 2 + i * Math.PI / 5;
            float rr = (i & 1) == 0 ? r * 0.29f : r * 0.13f;
            float px = (float) Math.cos(a) * rr;
            float py = -r * 0.68f + (float) Math.sin(a) * rr;
            if (i == 0) path.moveTo(px, py); else path.lineTo(px, py);
        }
        path.close();
        canvas.drawPath(path, paint);
        paint.setColor(withAlpha(Color.rgb(92, 154, 255), (int) (alpha * 0.58f)));
        canvas.drawCircle(0f, -r * 0.68f, r * 0.09f, paint);
        drawPores(canvas, r, alpha, Color.rgb(116, 174, 255), 12, 0.017f);
    }

    private void drawGrape(Canvas canvas, float r, int alpha) {
        // 用独立果粒、轮廓和高光替代旧版的一团暗色圆点，层次更清晰。
        for (int row = 0; row < 4; row++) {
            int count = row < 2 ? 4 : 5 - row;
            float grapeRadius = r * 0.235f;
            float y = -r * 0.48f + row * r * 0.30f;
            for (int col = 0; col < count; col++) {
                float x = (col - (count - 1) * 0.5f) * r * 0.32f
                        + (row % 2 == 0 ? -r * 0.025f : r * 0.025f);
                paint.setShader(new RadialGradient(x - grapeRadius * 0.34f,
                        y - grapeRadius * 0.42f, grapeRadius * 1.48f,
                        new int[]{withAlpha(Color.rgb(237, 255, 186), alpha),
                                withAlpha(Color.rgb(122, 193, 66), alpha),
                                withAlpha(Color.rgb(42, 103, 42), alpha)},
                        new float[]{0f, 0.48f, 1f}, Shader.TileMode.CLAMP));
                canvas.drawCircle(x, y, grapeRadius, paint);
                paint.setShader(null);
                stroke.setStrokeWidth(Math.max(0.9f, r * 0.018f));
                stroke.setColor(withAlpha(Color.rgb(31, 77, 36), (int) (alpha * 0.58f)));
                canvas.drawCircle(x, y, grapeRadius, stroke);
                paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.64f)));
                canvas.drawCircle(x - grapeRadius * 0.34f, y - grapeRadius * 0.38f,
                        grapeRadius * 0.14f, paint);
            }
        }
        paint.setShader(null);
    }

    private void drawLimeSlice(Canvas canvas, float r, int alpha) {
        // 青柠横切片：绿色果皮改成更细的一圈，并移动到切片最外缘。
        paint.setShader(null);
        paint.setColor(withAlpha(Color.rgb(216, 240, 126), alpha));
        canvas.drawCircle(0f, 0f, r * 0.90f, paint);
        paint.setColor(withAlpha(Color.rgb(232, 247, 158), alpha));
        canvas.drawCircle(0f, 0f, r * 0.84f, paint);
        paint.setColor(withAlpha(Color.rgb(249, 253, 211), (int) (alpha * 0.96f)));
        canvas.drawCircle(0f, 0f, r * 0.13f, paint);

        stroke.setStrokeCap(Paint.Cap.BUTT);
        stroke.setStrokeWidth(Math.max(1f, r * 0.046f));
        stroke.setColor(withAlpha(Color.rgb(250, 255, 220), (int) (alpha * 0.90f)));
        for (int i = 0; i < 9; i++) {
            double angle = Math.PI * 2.0 * i / 9.0;
            canvas.drawLine((float) Math.cos(angle) * r * 0.13f,
                    (float) Math.sin(angle) * r * 0.13f,
                    (float) Math.cos(angle) * r * 0.81f,
                    (float) Math.sin(angle) * r * 0.81f, stroke);
        }
        // 浅色内瓤线与最外层薄绿皮分开，轮廓不再显得粗重。
        stroke.setStrokeWidth(Math.max(1f, r * 0.024f));
        stroke.setColor(withAlpha(Color.rgb(244, 251, 191), (int) (alpha * 0.90f)));
        canvas.drawCircle(0f, 0f, r * 0.875f, stroke);
        stroke.setStrokeWidth(Math.max(1.2f, r * 0.055f));
        stroke.setColor(withAlpha(Color.rgb(68, 145, 34), (int) (alpha * 0.96f)));
        canvas.drawCircle(0f, 0f, r * 0.935f, stroke);
        stroke.setStrokeCap(Paint.Cap.ROUND);
    }

    private void drawCitrus(Canvas canvas, float r, int alpha, boolean lime) {
        if (lime) {
            drawPores(canvas, r, alpha, Color.rgb(224, 247, 163), 28, 0.012f);
            return;
        }

        // 橘子使用鲜亮橙色果皮、深色边缘和密集细小油胞，避免像普通橙色圆球。
        paint.setShader(new RadialGradient(-r * 0.35f, -r * 0.43f, r * 1.36f,
                new int[]{withAlpha(Color.rgb(255, 190, 63), alpha),
                        withAlpha(Color.rgb(250, 126, 18), alpha),
                        withAlpha(Color.rgb(177, 54, 5), alpha)},
                new float[]{0f, 0.52f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, r * 0.95f, paint);
        paint.setShader(null);
        drawPores(canvas, r, alpha, Color.rgb(255, 224, 134), 42, 0.010f);

        // 顶部果蒂凹口与底部轻微脐点，强化真实橘子的辨识度。
        paint.setColor(withAlpha(Color.rgb(155, 55, 8), (int) (alpha * 0.72f)));
        canvas.drawOval(-r * 0.22f, -r * 0.91f, r * 0.22f, -r * 0.70f, paint);
        paint.setColor(withAlpha(Color.rgb(231, 91, 7), (int) (alpha * 0.58f)));
        canvas.drawCircle(0f, r * 0.78f, r * 0.075f, paint);

        stroke.setStrokeWidth(Math.max(1f, r * 0.022f));
        stroke.setColor(withAlpha(Color.rgb(255, 213, 106), (int) (alpha * 0.34f)));
        oval.set(-r * 0.72f, -r * 0.72f, r * 0.72f, r * 0.72f);
        canvas.drawArc(oval, 198f, 86f, false, stroke);
    }

    private void drawOrangeStemAndLeaf(Canvas canvas, float r, int alpha) {
        // 短果蒂和贴近果面的叶片，让橘子与普通橙色圆球明显区分。
        paint.setShader(null);
        paint.setColor(withAlpha(Color.rgb(91, 60, 24), alpha));
        canvas.drawRoundRect(-r * 0.065f, -r * 1.04f, r * 0.065f, -r * 0.76f,
                r * 0.045f, r * 0.045f, paint);
        paint.setShader(new LinearGradient(0f, -r * 1.04f, r * 0.58f, -r * 0.73f,
                withAlpha(Color.rgb(139, 207, 70), alpha),
                withAlpha(Color.rgb(38, 116, 47), alpha), Shader.TileMode.CLAMP));
        path.reset();
        path.moveTo(r * 0.01f, -r * 0.91f);
        path.cubicTo(r * 0.22f, -r * 1.16f, r * 0.59f, -r * 1.08f, r * 0.62f, -r * 0.79f);
        path.cubicTo(r * 0.37f, -r * 0.70f, r * 0.15f, -r * 0.75f, r * 0.01f, -r * 0.91f);
        canvas.drawPath(path, paint);
        paint.setShader(null);
    }

    private void drawApple(Canvas canvas, float r, int alpha) {
        // 苹果使用深红侧影、顶部凹口与双肩弧线，和橙粉色蜜桃明确区分。
        paint.setShader(new RadialGradient(r * 0.40f, r * 0.20f, r * 0.92f,
                withAlpha(Color.rgb(104, 8, 26), (int) (alpha * 0.68f)),
                Color.argb(0, 104, 8, 26), Shader.TileMode.CLAMP));
        canvas.drawCircle(r * 0.30f, r * 0.17f, r * 0.84f, paint);
        paint.setShader(null);
        drawPores(canvas, r, alpha, Color.rgb(255, 174, 118), 13, 0.010f);
        paint.setColor(withAlpha(Color.rgb(66, 9, 20), (int) (alpha * 0.72f)));
        canvas.drawOval(-r * 0.25f, -r * 1.00f, r * 0.25f, -r * 0.72f, paint);
        stroke.setStrokeWidth(Math.max(1f, r * 0.045f));
        stroke.setColor(withAlpha(Color.rgb(255, 121, 116), (int) (alpha * 0.58f)));
        oval.set(-r * 0.78f, -r * 0.92f, r * 0.02f, -r * 0.20f);
        canvas.drawArc(oval, 212f, 92f, false, stroke);
        oval.set(-r * 0.02f, -r * 0.92f, r * 0.78f, -r * 0.20f);
        canvas.drawArc(oval, 236f, 92f, false, stroke);
    }

    private void drawPeach(Canvas canvas, float r, int alpha) {
        // 桃形轮廓已在外层构建；这里补充双侧绒面晕染和更明显的果沟。
        paint.setShader(new RadialGradient(r * 0.42f, r * 0.18f, r * 0.86f,
                withAlpha(Color.rgb(226, 76, 111), (int) (alpha * 0.62f)),
                Color.argb(0, 226, 76, 111), Shader.TileMode.CLAMP));
        canvas.drawOval(-r * 0.06f, -r * 0.68f, r * 0.96f, r * 0.86f, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1.2f, r * 0.072f));
        stroke.setColor(withAlpha(Color.rgb(157, 49, 82), (int) (alpha * 0.86f)));
        path.reset();
        path.moveTo(0f, -r * 0.88f);
        path.cubicTo(-r * 0.22f, -r * 0.28f, r * 0.22f, r * 0.26f,
                0f, r * 0.88f);
        path.cubicTo(-r * 0.02f, r * 0.96f, -r * 0.02f, r * 1.00f,
                0f, r * 0.92f);
        canvas.drawPath(path, stroke);
        drawPores(canvas, r, alpha, Color.rgb(255, 236, 210), 30, 0.010f);
    }

    private void drawPeachLeaf(Canvas canvas, float r, int alpha) {
        canvas.save();
        // 叶子缩短并整体上提，尽量不遮住桃子底部双弧轮廓。
        canvas.rotate(-8f);

        stroke.setStrokeWidth(Math.max(1.0f, r * 0.036f));
        stroke.setColor(withAlpha(Color.rgb(77, 65, 30), (int) (alpha * 0.96f)));
        canvas.drawLine(-r * 0.02f, -r * 0.82f,
                r * 0.13f, -r * 0.97f, stroke);

        paint.setShader(new LinearGradient(0f, -r * 0.99f,
                r * 0.58f, -r * 1.15f,
                withAlpha(Color.rgb(112, 207, 75), alpha),
                withAlpha(Color.rgb(24, 103, 48), alpha), Shader.TileMode.CLAMP));
        path.reset();
        path.moveTo(r * 0.05f, -r * 0.97f);
        path.cubicTo(r * 0.21f, -r * 1.20f, r * 0.55f, -r * 1.23f,
                r * 0.64f, -r * 1.04f);
        path.cubicTo(r * 0.46f, -r * 0.92f, r * 0.23f, -r * 0.90f,
                r * 0.05f, -r * 0.97f);
        path.close();
        canvas.drawPath(path, paint);
        paint.setShader(null);

        // 深色实线外轮廓避免叶片因背景或桃子高光而显得半透明。
        stroke.setStrokeWidth(Math.max(0.95f, r * 0.024f));
        stroke.setColor(withAlpha(Color.rgb(20, 82, 40), (int) (alpha * 0.96f)));
        canvas.drawPath(path, stroke);
        stroke.setStrokeWidth(Math.max(0.85f, r * 0.018f));
        stroke.setColor(withAlpha(Color.rgb(191, 237, 112), (int) (alpha * 0.88f)));
        canvas.drawLine(r * 0.10f, -r * 0.98f,
                r * 0.53f, -r * 1.07f, stroke);
        canvas.restore();
    }

    private void drawCoconut(Canvas canvas, float r, int alpha) {
        for (int i = 0; i < 46; i++) {
            float x = -r + 2f * r * i / 45f;
            float bend = (float) Math.sin(i * 2.39996f) * r * 0.035f;
            stroke.setStrokeWidth(r * (i % 4 == 0 ? 0.014f : 0.006f));
            stroke.setColor(withAlpha(i % 3 == 0 ? Color.rgb(71, 42, 25)
                    : Color.rgb(219, 175, 121), (int) (alpha * (i % 3 == 0 ? 0.32f : 0.38f))));
            path.reset();
            path.moveTo(x * 0.56f, -r);
            path.cubicTo(x * 1.16f + bend, -r * 0.34f,
                    x * 1.15f - bend, r * 0.34f, x * 0.60f, r);
            canvas.drawPath(path, stroke);
        }
        // 三个芽眼是椰子的识别特征，椭圆凹窝加边缘高光。
        for (int i = 0; i < 3; i++) {
            float x = (i - 1) * r * 0.22f;
            float y = -r * (i == 1 ? 0.53f : 0.35f);
            paint.setColor(withAlpha(Color.rgb(61, 35, 23), (int) (alpha * 0.94f)));
            canvas.drawOval(x - r * 0.085f, y - r * 0.065f,
                    x + r * 0.085f, y + r * 0.065f, paint);
            stroke.setStrokeWidth(r * 0.014f);
            stroke.setColor(withAlpha(Color.rgb(237, 188, 128), (int) (alpha * 0.55f)));
            canvas.drawArc(x - r * 0.09f, y - r * 0.07f,
                    x + r * 0.09f, y + r * 0.07f, 12f, 155f, false, stroke);
        }
    }

    private void drawMelon(Canvas canvas, float r, int alpha) {
        // 不规则弯曲网纹，加深沟底再覆浅色隆起；不改变原本轮廓、等级或配色。
        for (int pass = 0; pass < 2; pass++) {
            stroke.setStrokeWidth(r * (pass == 0 ? 0.026f : 0.011f));
            stroke.setColor(withAlpha(pass == 0 ? Color.rgb(132, 151, 70)
                    : Color.rgb(253, 243, 191), (int) (alpha * (pass == 0 ? 0.33f : 0.76f))));
            for (int direction = -1; direction <= 1; direction += 2) {
                for (int i = -8; i <= 8; i++) {
                    path.reset();
                    for (int step = 0; step <= 14; step++) {
                        float x = -r + step * r / 7f;
                        float y = i * r * 0.23f + direction * x * 0.82f
                                + (float) Math.sin(step * 0.79f + i * 1.71f) * r * 0.045f;
                        if (step == 0) path.moveTo(x, y); else path.lineTo(x, y);
                    }
                    canvas.drawPath(path, stroke);
                }
            }
        }
        drawPores(canvas, r, alpha, Color.rgb(98, 133, 48), 13, 0.013f);
    }

    private void drawDragonFruit(Canvas canvas, float r, int alpha) {
        // 去掉外侧绿色鳞片，只保留更简洁的粉红果皮、乳白果肉和黑籽。
        paint.setColor(withAlpha(Color.rgb(255, 246, 238), (int) (alpha * 0.97f)));
        canvas.drawOval(-r * 0.67f, -r * 0.72f, r * 0.67f, r * 0.72f, paint);
        stroke.setStrokeWidth(Math.max(1.0f, r * 0.030f));
        stroke.setColor(withAlpha(Color.rgb(198, 33, 100), (int) (alpha * 0.78f)));
        canvas.drawOval(-r * 0.68f, -r * 0.73f, r * 0.68f, r * 0.73f, stroke);

        // 轻微的粉色内轮廓让果皮更有层次，但不再出现绿色外鳞片。
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.018f));
        stroke.setColor(withAlpha(Color.rgb(233, 123, 169), (int) (alpha * 0.42f)));
        canvas.drawOval(-r * 0.61f, -r * 0.66f, r * 0.61f, r * 0.66f, stroke);

        // 固定分布的黑籽不使用随机数，位图缓存与回放都保持完全一致。
        final float[] seedX = {-0.42f, -0.16f, 0.13f, 0.39f, -0.31f, 0.02f,
                0.31f, -0.44f, -0.10f, 0.22f, 0.45f, -0.25f, 0.08f, 0.33f,
                -0.39f, -0.05f, 0.27f};
        final float[] seedY = {-0.43f, -0.52f, -0.47f, -0.31f, -0.18f, -0.23f,
                -0.08f, 0.08f, 0.03f, 0.15f, 0.24f, 0.34f, 0.31f, 0.45f,
                0.51f, 0.54f, 0.57f};
        paint.setColor(withAlpha(Color.rgb(36, 27, 31), (int) (alpha * 0.92f)));
        for (int i = 0; i < seedX.length; i++) {
            canvas.save();
            canvas.translate(seedX[i] * r, seedY[i] * r);
            canvas.rotate((i * 37f) % 180f);
            canvas.drawOval(-r * 0.020f, -r * 0.038f,
                    r * 0.020f, r * 0.038f, paint);
            canvas.restore();
        }
    }

    private void drawWatermelon(Canvas canvas, float r, int alpha, boolean royal) {
        stroke.setStrokeWidth(r * (royal ? 0.11f : 0.095f));
        stroke.setColor(withAlpha(royal ? Color.rgb(188, 88, 35) : Color.rgb(18, 91, 48),
                (int) (alpha * 0.72f)));
        for (int i = -4; i <= 4; i++) {
            float x = i * r * 0.28f;
            path.reset();
            path.moveTo(x * 0.45f, -r);
            path.cubicTo(x * 1.35f - r * 0.11f, -r * 0.30f,
                    x * 1.35f + r * 0.11f, r * 0.30f, x * 0.45f, r);
            canvas.drawPath(path, stroke);
        }
        if (royal) {
            paint.setShader(new RadialGradient(0f, 0f, r,
                    withAlpha(Color.rgb(255, 227, 113), (int) (alpha * 0.22f)),
                    Color.argb(0, 255, 227, 113), Shader.TileMode.CLAMP));
            canvas.drawCircle(0f, 0f, r, paint);
            paint.setShader(null);
        }
    }

    private void drawStemAndLeaf(Canvas canvas, float r, int alpha, int level) {
        paint.setColor(withAlpha(Color.rgb(79, 52, 23), alpha));
        canvas.save();
        canvas.rotate(level == 5 ? 12f : -8f);
        canvas.drawRoundRect(-r * 0.075f, -r * 1.13f, r * 0.075f, -r * 0.70f,
                r * 0.05f, r * 0.05f, paint);
        paint.setShader(new LinearGradient(0f, -r * 1.08f, r * 0.55f, -r * 0.68f,
                withAlpha(Color.rgb(146, 220, 80), alpha),
                withAlpha(Color.rgb(34, 112, 48), alpha), Shader.TileMode.CLAMP));
        path.reset();
        path.moveTo(r * 0.02f, -r * 0.94f);
        path.cubicTo(r * 0.28f, -r * 1.25f, r * 0.67f, -r * 1.11f, r * 0.69f, -r * 0.78f);
        path.cubicTo(r * 0.39f, -r * 0.69f, r * 0.17f, -r * 0.75f, r * 0.02f, -r * 0.94f);
        canvas.drawPath(path, paint);
        paint.setShader(null);
        canvas.restore();
    }

    private void drawCrown(Canvas canvas, float r, int alpha) {
        paint.setShader(new LinearGradient(0f, -r * 1.35f, 0f, -r * 0.72f,
                withAlpha(Color.rgb(255, 244, 148), alpha),
                withAlpha(Color.rgb(219, 143, 28), alpha), Shader.TileMode.CLAMP));
        path.reset();
        path.moveTo(-r * 0.53f, -r * 0.75f);
        path.lineTo(-r * 0.64f, -r * 1.22f);
        path.lineTo(-r * 0.25f, -r * 0.98f);
        path.lineTo(0f, -r * 1.39f);
        path.lineTo(r * 0.25f, -r * 0.98f);
        path.lineTo(r * 0.64f, -r * 1.22f);
        path.lineTo(r * 0.53f, -r * 0.75f);
        path.close();
        canvas.drawPath(path, paint);
        paint.setShader(null);
    }

    private void drawPores(Canvas canvas, float r, int alpha, int color, int count, float sizeFactor) {
        paint.setShader(null);
        paint.setColor(withAlpha(color, (int) (alpha * 0.35f)));
        for (int i = 0; i < count; i++) {
            double a = i * 2.399963229728653;
            float rr = r * (0.18f + 0.72f * ((i * 37) % 101) / 101f);
            float x = (float) Math.cos(a) * rr;
            float y = (float) Math.sin(a) * rr;
            canvas.drawCircle(x, y, Math.max(0.8f, r * sizeFactor * (0.7f + (i % 4) * 0.16f)), paint);
        }
    }

    private void drawPlanula(Canvas canvas, float r, int alpha,
                             int primary, int secondary, float animationPhase) {
        drawCachedLayer(canvas, ThemeData.ThemeKind.JELLYFISH, 0, r, alpha, 5);
        // 幼体边缘用短小纤毛表现，不再是小水母的触手造型。
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.022f));
        stroke.setColor(withAlpha(mix(secondary, Color.rgb(22, 53, 118), 0.28f),
                (int) (alpha * 0.90f)));
        for (int i = 0; i < 12; i++) {
            double a = Math.PI * (0.10 + i * 0.80 / 11.0);
            float sx = (float) Math.cos(a) * r * 0.58f;
            float sy = (float) Math.sin(a) * r * 0.66f - r * 0.02f;
            float wag = (float) Math.sin(animationPhase * 1.24f + i * 0.72f) * r * 0.05f;
            float ex = (float) Math.cos(a) * r * 0.76f + wag * 0.42f;
            float ey = (float) Math.sin(a) * r * 0.84f + wag * 0.24f;
            canvas.drawLine(sx, sy, ex, ey, stroke);
        }

    }

    private void drawPlanulaBody(Canvas canvas, float r, int alpha,
                                 int primary, int secondary) {
        paint.setShader(new RadialGradient(0f, 0f, r * 1.08f,
                withAlpha(mix(primary, Color.WHITE, 0.40f), (int) (alpha * 0.54f)),
                withAlpha(primary, 0), Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, r * 1.04f, paint);
        paint.setShader(null);

        path.reset();
        path.addOval(-r * 0.62f, -r * 0.74f, r * 0.62f, r * 0.78f, Path.Direction.CW);
        paint.setShader(new RadialGradient(-r * 0.14f, -r * 0.28f, r * 1.02f,
                new int[]{withAlpha(mix(primary, Color.WHITE, 0.62f), (int) (alpha * 0.98f)),
                        withAlpha(primary, alpha), withAlpha(secondary, alpha)},
                new float[]{0f, 0.44f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);

        stroke.setStrokeWidth(Math.max(1.0f, r * 0.044f));
        stroke.setColor(withAlpha(mix(secondary, Color.rgb(17, 48, 88), 0.34f),
                (int) (alpha * 0.88f)));
        canvas.drawPath(path, stroke);

        paint.setColor(withAlpha(mix(primary, Color.WHITE, 0.18f), (int) (alpha * 0.72f)));
        canvas.drawCircle(0f, -r * 0.08f, r * 0.22f, paint);
        paint.setColor(withAlpha(mix(secondary, Color.WHITE, 0.22f), (int) (alpha * 0.58f)));
        canvas.drawCircle(-r * 0.17f, r * 0.11f, r * 0.07f, paint);
        canvas.drawCircle(r * 0.15f, r * 0.14f, r * 0.06f, paint);

        paint.setShader(new RadialGradient(-r * 0.22f, -r * 0.46f, r * 0.32f,
                withAlpha(Color.WHITE, (int) (alpha * 0.80f)),
                withAlpha(Color.WHITE, 0), Shader.TileMode.CLAMP));
        canvas.drawOval(-r * 0.46f, -r * 0.60f, r * 0.02f, -r * 0.22f, paint);
        paint.setShader(null);
    }

    private void drawJellyfish(Canvas canvas, int level, float r, int alpha,
                               float animationPhase) {
        int primary = ThemeData.primary(ThemeData.ThemeKind.JELLYFISH, level);
        int secondary = ThemeData.secondary(ThemeData.ThemeKind.JELLYFISH, level);
        float pulse = 1f + (level % 3) * 0.025f
                + (float) Math.sin(animationPhase * 0.91f) * 0.018f;

        if (level == 0) {
            drawPlanula(canvas, r, alpha, primary, secondary, animationPhase);
            return;
        }

        drawCachedLayer(canvas, ThemeData.ThemeKind.JELLYFISH, level, r, alpha, 1);
        drawJellyTentacles(canvas, level, r, alpha, primary, secondary, pulse, animationPhase);
        drawCachedLayer(canvas, ThemeData.ThemeKind.JELLYFISH, level, r, alpha, 2);
    }

    private void drawJellyGlow(Canvas canvas, int level, float r, int alpha) {
        int primary = ThemeData.primary(ThemeData.ThemeKind.JELLYFISH, level);
        paint.setShader(new RadialGradient(0f, 0f, r * 1.22f,
                withAlpha(mix(primary, Color.WHITE, 0.34f), (int) (alpha * 0.58f)),
                withAlpha(primary, 0), Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, r * 1.18f, paint);
        paint.setShader(null);

    }

    private void drawJellyBell(Canvas canvas, int level, float r, int alpha) {
        int primary = ThemeData.primary(ThemeData.ThemeKind.JELLYFISH, level);
        int secondary = ThemeData.secondary(ThemeData.ThemeKind.JELLYFISH, level);
        // 伞盖：半透明渐变与内部生殖腺纹理。
        path.reset();
        if (level == 5) {
            // 箱水母使用近方形伞盖，不再只是换颜色和大小。
            path.moveTo(-r * 0.76f, r * 0.02f);
            path.lineTo(-r * 0.69f, -r * 0.68f);
            path.quadTo(0f, -r * 1.03f, r * 0.69f, -r * 0.68f);
            path.lineTo(r * 0.76f, r * 0.02f);
            path.quadTo(r * 0.38f, r * 0.16f, 0f, r * 0.08f);
            path.quadTo(-r * 0.38f, r * 0.16f, -r * 0.76f, r * 0.02f);
        } else {
            path.moveTo(-r * 0.82f, -r * 0.02f);
            path.cubicTo(-r * 0.82f, -r * 0.78f, -r * 0.38f, -r * 0.94f, 0f, -r * 0.96f);
            path.cubicTo(r * 0.42f, -r * 0.94f, r * 0.84f, -r * 0.70f, r * 0.82f, -r * 0.02f);
            path.cubicTo(r * 0.55f, r * 0.12f, r * 0.28f, r * 0.04f, 0f, r * 0.16f);
            path.cubicTo(-r * 0.28f, r * 0.04f, -r * 0.56f, r * 0.12f, -r * 0.82f, -r * 0.02f);
        }
        path.close();
        paint.setShader(new RadialGradient(-r * 0.25f, -r * 0.52f, r * 1.2f,
                new int[]{withAlpha(mix(primary, Color.WHITE, 0.56f), (int) (alpha * 0.98f)),
                        withAlpha(primary, (int) (alpha * 0.98f)),
                        withAlpha(secondary, alpha)},
                new float[]{0f, 0.46f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);

        // 外轮廓只描伞盖上方和两侧；下缘交给后面的单条波浪线，避免出现“两条帽檐”。
        path.reset();
        if (level == 5) {
            path.moveTo(-r * 0.76f, r * 0.02f);
            path.lineTo(-r * 0.69f, -r * 0.68f);
            path.quadTo(0f, -r * 1.03f, r * 0.69f, -r * 0.68f);
            path.lineTo(r * 0.76f, r * 0.02f);
        } else {
            path.moveTo(-r * 0.82f, -r * 0.02f);
            path.cubicTo(-r * 0.82f, -r * 0.78f, -r * 0.38f, -r * 0.94f, 0f, -r * 0.96f);
            path.cubicTo(r * 0.42f, -r * 0.94f, r * 0.84f, -r * 0.70f, r * 0.82f, -r * 0.02f);
        }
        stroke.setStrokeWidth(Math.max(1.1f, r * 0.052f));
        stroke.setColor(withAlpha(mix(secondary, Color.rgb(14, 51, 83), 0.30f),
                (int) (alpha * 0.86f)));
        canvas.drawPath(path, stroke);

        paint.setColor(withAlpha(mix(primary, Color.WHITE, 0.28f), (int) (alpha * 0.76f)));
        int lobes = 3 + level % 6;
        for (int i = 0; i < lobes; i++) {
            double a = Math.PI * 2 * i / lobes + level * 0.22;
            float cx = (float) Math.cos(a) * r * 0.29f;
            float cy = -r * 0.37f + (float) Math.sin(a) * r * 0.20f;
            canvas.drawOval(cx - r * 0.10f, cy - r * 0.15f, cx + r * 0.10f, cy + r * 0.15f, paint);
        }

        drawJellySignature(canvas, level, r, alpha, primary, secondary);

        // 伞盖下缘改为与两侧轮廓直接连上的单条弧形波浪帽檐，避免出现断开、缝隙或过平的底边。
        stroke.setStrokeWidth(Math.max(1f, r * 0.046f));
        stroke.setColor(withAlpha(mix(secondary, Color.rgb(14, 51, 83), 0.28f),
                (int) (alpha * 0.86f)));
        path.reset();
        float hemStartX = level == 5 ? -r * 0.76f : -r * 0.82f;
        float hemEndX = level == 5 ? r * 0.76f : r * 0.82f;
        float hemStartY = level == 5 ? r * 0.02f : -r * 0.02f;
        float segmentW = (hemEndX - hemStartX) / 6f;
        path.moveTo(hemStartX, hemStartY);
        for (int i = 0; i < 6; i++) {
            float sx = hemStartX + segmentW * i;
            float ex = sx + segmentW;
            float mid = (sx + ex) * 0.5f;
            float centerFactor = 1f - Math.min(1f, Math.abs(mid) / Math.max(r * 0.82f, 1f));
            float endY = hemStartY + r * (level == 5 ? 0.010f : 0.016f) + centerFactor * r * 0.010f;
            float crestY = hemStartY + r * (level == 5 ? 0.074f : 0.090f) + centerFactor * r * 0.010f;
            path.quadTo(mid, crestY, ex, endY);
        }
        canvas.drawPath(path, stroke);

        paint.setShader(new RadialGradient(-r * 0.32f, -r * 0.58f, r * 0.36f,
                withAlpha(Color.WHITE, (int) (alpha * 0.82f)),
                withAlpha(Color.WHITE, 0), Shader.TileMode.CLAMP));
        canvas.drawOval(-r * 0.63f, -r * 0.82f, r * 0.05f, -r * 0.23f, paint);
        paint.setShader(null);
    }

    private void drawJellyTentacles(Canvas canvas, int level, float r, int alpha,
                                    int primary, int secondary, float pulse,
                                    float animationPhase) {
        // 五条细触手（两条后层、中央三条前景）加三条口腕，总数固定为8条。
        // 以前最高会达到8条细触手 + 3条口腕 = 11条，画面过密。
        int tentacles = 5;
        int firstFront = 1;

        // 先画后层，再画中央三条前景触手。前景只轻微提亮，保留清楚但自然的遮挡关系。
        for (int pass = 0; pass < 2; pass++) {
            boolean drawFront = pass == 1;
            for (int i = 0; i < tentacles; i++) {
                boolean front = i >= firstFront && i < firstFront + 3;
                if (front != drawFront) continue;
                drawSingleJellyTentacle(canvas, level, r, alpha, primary, secondary,
                        animationPhase, tentacles, i, front);
            }
        }

        // 三条较宽口腕作为最前层；进一步提亮，与后层触手形成清楚但不刺眼的前后关系。
        int arms = 3;
        stroke.setStrokeWidth(Math.max(1.1f, r * (0.046f + level * 0.0012f)));
        int armBase;
        if (level == 5) {
            armBase = Color.rgb(47, 91, 158);
        } else if (level == 8) {
            // 僧帽水母使用深靛紫口腕，避免与浅蓝海水和浅蓝气囊混在一起。
            armBase = Color.rgb(70, 38, 148);
        } else if (level <= 3) {
            armBase = mix(secondary, Color.rgb(31, 63, 132), 0.34f);
        } else {
            armBase = mix(primary, secondary, 0.42f);
        }
        float armLighten = level == 8 ? 0.30f
                : (level <= 3 ? 0.26f : (level == 5 ? 0.23f : 0.19f));
        int armColor = mix(armBase, Color.WHITE, armLighten);
        stroke.setColor(withAlpha(armColor, (int) (alpha * 0.94f)));
        for (int i = 0; i < arms; i++) {
            float offset = (i - 1f) * r * 0.22f;
            float local = animationPhase * (0.84f - level * 0.010f + i * 0.034f)
                    + i * 1.31f + level * 0.24f;
            float flow1 = (float) Math.sin(local) * r * 0.080f;
            float flow2 = (float) Math.sin(local * 0.77f + 1.18f) * r * 0.105f;
            path.reset();
            path.moveTo(offset, r * 0.08f);
            path.cubicTo(offset + r * 0.12f + flow1, r * 0.30f,
                    offset - r * 0.10f + flow2, r * 0.58f,
                    offset + (i % 2 == 0 ? r * 0.06f : -r * 0.06f)
                            + flow1 * 0.50f,
                    r * 0.73f * pulse);
            canvas.drawPath(path, stroke);
        }
    }

    private void drawSingleJellyTentacle(Canvas canvas, int level, float r, int alpha,
                                         int primary, int secondary, float animationPhase,
                                         int tentacles, int i, boolean front) {
        float sizeFrequency = 1.14f - level * 0.022f;
        float t = tentacles == 1 ? 0.5f : i / (float) (tentacles - 1);
        float sx = -r * 0.57f + t * r * 1.14f;
        float local = animationPhase * (sizeFrequency + (i % 3) * 0.030f)
                + i * 0.83f + level * 0.37f;
        float endY = r * (0.76f + ((i * 31 + level * 13) % 6) * 0.045f)
                + (float) Math.cos(local * 0.74f) * r * 0.030f;
        float direction = i % 2 == 0 ? 1f : -1f;
        float baseSway = direction * r * (0.105f + level * 0.0035f);
        float upperFlow = (float) Math.sin(local) * r * (0.070f + level * 0.0015f);
        float lowerFlow = (float) Math.sin(local * 0.82f + 1.42f) * r * 0.095f;
        float tipFlow = (float) Math.sin(local * 0.63f + 2.20f) * r * 0.105f;

        int backColor;
        if (level == 5) {
            // 箱水母使用偏蓝紫的深色触手，与青色海水和青色伞盖明显分离。
            backColor = Color.rgb(35, 72, 145);
        } else if (level == 8) {
            // 僧帽水母的浅蓝伞体容易与海水接近，触手单独改为更饱和的深靛紫。
            backColor = Color.rgb(62, 32, 142);
        } else if (level <= 3) {
            backColor = mix(secondary, Color.rgb(18, 42, 108), 0.50f);
        } else {
            backColor = mix(primary, secondary, 0.44f);
        }
        float frontLighten = level == 8 ? 0.34f
                : (level <= 3 ? 0.28f : (level == 5 ? 0.25f : 0.21f));
        int tentacleColor = front
                ? mix(backColor, Color.WHITE, frontLighten)
                : backColor;
        float opacity = front ? 0.96f : 0.70f;
        stroke.setStrokeWidth(Math.max(1f,
                r * (0.029f + (i % 3) * 0.005f + (front ? 0.006f : 0f))));
        stroke.setColor(withAlpha(tentacleColor, (int) (alpha * opacity)));
        path.reset();
        path.moveTo(sx, r * 0.10f);
        path.cubicTo(sx + baseSway + upperFlow,
                r * (0.31f + (float) Math.sin(local * 0.57f) * 0.018f),
                sx - baseSway * 1.05f + lowerFlow,
                endY * (0.69f + (float) Math.cos(local * 0.44f) * 0.025f),
                sx + baseSway * 0.34f + tipFlow, endY);
        canvas.drawPath(path, stroke);
    }

    private void drawJellySignature(Canvas canvas, int level, float r, int alpha,
                                    int primary, int secondary) {
        paint.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeWidth(Math.max(1f, r * 0.035f));
        stroke.setColor(withAlpha(mix(secondary, Color.rgb(31, 34, 91), 0.18f),
                (int) (alpha * 0.72f)));
        paint.setColor(withAlpha(mix(secondary, Color.WHITE, 0.18f),
                (int) (alpha * 0.74f)));

        switch (level) {
            case 0:
                // 浮浪幼虫已改为独立绘制，此处留空。
                break;
            case 1:
                // 灯塔水母本体改为半透明白色，内部保留现实中醒目的暖红/橙色胃腔。
                paint.setColor(withAlpha(Color.rgb(255, 174, 77), (int) (alpha * 0.82f)));
                canvas.drawRoundRect(-r * 0.105f, -r * 0.70f, r * 0.105f, -r * 0.18f,
                        r * 0.08f, r * 0.08f, paint);
                paint.setColor(withAlpha(Color.rgb(226, 64, 72), (int) (alpha * 0.94f)));
                path.reset();
                path.moveTo(0f, -r * 0.34f);
                path.cubicTo(-r * 0.18f, -r * 0.45f, -r * 0.22f, -r * 0.25f, 0f, -r * 0.15f);
                path.cubicTo(r * 0.22f, -r * 0.25f, r * 0.18f, -r * 0.45f, 0f, -r * 0.34f);
                path.close();
                canvas.drawPath(path, paint);
                paint.setColor(withAlpha(Color.rgb(255, 207, 104), (int) (alpha * 0.92f)));
                canvas.drawCircle(0f, -r * 0.67f, r * 0.095f, paint);
                break;
            case 2:
                // 海月水母：经典四叶生殖腺。
                for (int i = 0; i < 4; i++) {
                    double a = Math.PI * 0.5 * i + Math.PI * 0.25;
                    float x = (float) Math.cos(a) * r * 0.21f;
                    float y = -r * 0.38f + (float) Math.sin(a) * r * 0.18f;
                    canvas.drawOval(x - r * 0.11f, y - r * 0.15f,
                            x + r * 0.11f, y + r * 0.15f, stroke);
                }
                break;
            case 3:
                // 紫纹水母：纵向放射纹。
                for (int i = -2; i <= 2; i++) {
                    float x = i * r * 0.20f;
                    path.reset();
                    path.moveTo(x * 0.35f, -r * 0.82f);
                    path.quadTo(x * 1.15f, -r * 0.50f, x, -r * 0.12f);
                    canvas.drawPath(path, stroke);
                }
                break;
            case 4:
                // 霞水母：暖色放射光芒。
                stroke.setColor(withAlpha(Color.rgb(255, 223, 151), (int) (alpha * 0.82f)));
                for (int i = 0; i < 7; i++) {
                    double a = Math.PI * 2.0 * i / 7.0;
                    canvas.drawLine(0f, -r * 0.40f,
                            (float) Math.cos(a) * r * 0.48f,
                            -r * 0.40f + (float) Math.sin(a) * r * 0.32f, stroke);
                }
                break;
            case 5:
                // 箱水母：菱形窗口。
                path.reset();
                path.moveTo(0f, -r * 0.73f);
                path.lineTo(r * 0.34f, -r * 0.42f);
                path.lineTo(0f, -r * 0.12f);
                path.lineTo(-r * 0.34f, -r * 0.42f);
                path.close();
                canvas.drawPath(path, stroke);
                break;
            case 6:
                // 狮鬃水母：密集鬃毛圆点。
                for (int i = 0; i < 10; i++) {
                    double a = Math.PI * 2.0 * i / 10.0;
                    canvas.drawCircle((float) Math.cos(a) * r * 0.34f,
                            -r * 0.39f + (float) Math.sin(a) * r * 0.25f,
                            r * 0.055f, paint);
                }
                break;
            case 7:
                // 黄金水母：金色核心与光环。
                paint.setColor(withAlpha(Color.rgb(255, 238, 128), alpha));
                canvas.drawCircle(0f, -r * 0.40f, r * 0.18f, paint);
                oval.set(-r * 0.38f, -r * 0.69f, r * 0.38f, -r * 0.11f);
                canvas.drawOval(oval, stroke);
                break;
            case 8:
                // 僧帽水母：漂浮气囊与斜帆轮廓。
                paint.setColor(withAlpha(mix(primary, Color.WHITE, 0.26f), (int) (alpha * 0.84f)));
                canvas.drawOval(-r * 0.30f, -r * 0.60f, r * 0.32f, -r * 0.28f, paint);
                path.reset();
                path.moveTo(-r * 0.02f, -r * 0.62f);
                path.lineTo(r * 0.19f, -r * 0.88f);
                path.lineTo(r * 0.24f, -r * 0.48f);
                path.close();
                canvas.drawPath(path, stroke);
                oval.set(-r * 0.30f, -r * 0.60f, r * 0.32f, -r * 0.28f);
                canvas.drawOval(oval, stroke);
                break;
            case 9:
                // 星云水母：双旋臂。
                oval.set(-r * 0.45f, -r * 0.72f, r * 0.45f, -r * 0.08f);
                canvas.drawArc(oval, 18f, 230f, false, stroke);
                oval.inset(r * 0.14f, r * 0.10f);
                canvas.drawArc(oval, 198f, 210f, false, stroke);
                break;
            case 10:
            default:
                // 月神水母：醒目的八芒星核心。
                path.reset();
                for (int i = 0; i < 16; i++) {
                    double a = -Math.PI / 2.0 + i * Math.PI / 8.0;
                    float rr = (i & 1) == 0 ? r * 0.27f : r * 0.11f;
                    float x = (float) Math.cos(a) * rr;
                    float y = -r * 0.40f + (float) Math.sin(a) * rr;
                    if (i == 0) path.moveTo(x, y); else path.lineTo(x, y);
                }
                path.close();
                canvas.drawPath(path, paint);
                break;
        }
    }

    private void drawPlanet(Canvas canvas, int level, float r, int alpha) {
        if (level == 10) drawCachedLayer(canvas, ThemeData.ThemeKind.PLANET, level, r, alpha, 4);
        if (level == 8) drawSaturnBackRing(canvas, r, alpha);
        if (level == 10) drawSolarBackRing(canvas, r, alpha);
        if (level == 8 || level == 10) {
            drawCachedLayer(canvas, ThemeData.ThemeKind.PLANET, level, r, alpha, 3);
        } else drawPlanetCore(canvas, level, r, alpha);
        if (level == 8) drawSaturnFrontRing(canvas, r, alpha);
        if (level == 10) drawSolarFrontRing(canvas, r, alpha);
    }

    private void drawPlanetCore(Canvas canvas, int level, float r, int alpha) {
        int primary = ThemeData.primary(ThemeData.ThemeKind.PLANET, level);
        int secondary = ThemeData.secondary(ThemeData.ThemeKind.PLANET, level);
        paint.setShader(new RadialGradient(0f, 0f, r * 1.18f,
                withAlpha(mix(primary, Color.WHITE, 0.18f), (int) (alpha * 0.38f)),
                withAlpha(primary, 0), Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, r * 1.18f, paint);

        paint.setShader(new RadialGradient(-r * 0.34f, -r * 0.40f, r * 1.48f,
                new int[]{withAlpha(mix(primary, Color.WHITE, 0.42f), alpha),
                        withAlpha(primary, alpha), withAlpha(secondary, alpha)},
                new float[]{0f, 0.48f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, r, paint);
        paint.setShader(null);

        canvas.save();
        path.reset();
        path.addCircle(0f, 0f, r * 0.98f, Path.Direction.CW);
        canvas.clipPath(path);
        switch (level) {
            case 0:
                drawMeteorSurface(canvas, r, alpha);
                break;
            case 1:
                drawMoonSurface(canvas, r, alpha);
                break;
            case 2:
                drawMercurySurface(canvas, r, alpha);
                break;
            case 3:
                drawMars(canvas, r, alpha);
                break;
            case 4:
                drawVenus(canvas, r, alpha);
                break;
            case 5:
                drawEarth(canvas, r, alpha);
                break;
            case 6:
                drawGasBands(canvas, r, alpha, Color.rgb(67, 158, 235), false);
                break;
            case 7:
                drawGasBands(canvas, r, alpha, Color.rgb(174, 241, 234), false);
                break;
            case 8:
                drawGasBands(canvas, r, alpha, Color.rgb(151, 151, 255), false);
                break;
            case 9:
                drawGasBands(canvas, r, alpha, Color.rgb(236, 196, 142), true);
                break;
            case 10:
                drawSunSurface(canvas, r, alpha);
                break;
            default:
                break;
        }
        canvas.restore();

        stroke.setStrokeWidth(Math.max(1.2f, r * 0.038f));
        stroke.setColor(withAlpha(mix(secondary, Color.BLACK, 0.22f), (int) (alpha * 0.68f)));
        canvas.drawCircle(0f, 0f, r * 0.975f, stroke);
        stroke.setStrokeWidth(Math.max(1.1f, r * 0.026f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.48f)));
        oval.set(-r * 0.95f, -r * 0.95f, r * 0.95f, r * 0.95f);
        canvas.drawArc(oval, 198f, 112f, false, stroke);
        paint.setShader(new RadialGradient(-r * 0.36f, -r * 0.44f, r * 0.40f,
                withAlpha(Color.WHITE, (int) (alpha * 0.66f)),
                withAlpha(Color.WHITE, 0), Shader.TileMode.CLAMP));
        canvas.drawCircle(-r * 0.31f, -r * 0.38f, r * 0.40f, paint);
        paint.setShader(null);

    }

    private void drawMeteorSurface(Canvas canvas, float r, int alpha) {
        // 陨石：棱面、熔岩裂纹与不规则岩块，和圆润月球彻底分开。
        int[] facetColors = {
                Color.rgb(78, 58, 52), Color.rgb(116, 82, 65),
                Color.rgb(153, 105, 72), Color.rgb(62, 50, 51)
        };
        for (int i = 0; i < 7; i++) {
            double a = i * Math.PI * 2.0 / 7.0 + 0.26;
            double b = a + 0.92;
            path.reset();
            path.moveTo(0f, 0f);
            path.lineTo((float) Math.cos(a) * r, (float) Math.sin(a) * r);
            path.lineTo((float) Math.cos(b) * r, (float) Math.sin(b) * r);
            path.close();
            paint.setColor(withAlpha(facetColors[i % facetColors.length], (int) (alpha * 0.72f)));
            canvas.drawPath(path, paint);
        }
        stroke.setStrokeWidth(Math.max(1f, r * 0.045f));
        stroke.setColor(withAlpha(Color.rgb(255, 142, 62), (int) (alpha * 0.78f)));
        path.reset();
        path.moveTo(-r * 0.62f, -r * 0.28f);
        path.lineTo(-r * 0.22f, -r * 0.08f);
        path.lineTo(-r * 0.35f, r * 0.20f);
        path.lineTo(r * 0.12f, r * 0.34f);
        path.lineTo(r * 0.42f, r * 0.68f);
        canvas.drawPath(path, stroke);
        paint.setColor(withAlpha(Color.rgb(40, 30, 31), (int) (alpha * 0.82f)));
        canvas.drawOval(r * 0.18f, -r * 0.64f, r * 0.69f, -r * 0.18f, paint);
        canvas.drawOval(-r * 0.70f, r * 0.28f, -r * 0.30f, r * 0.62f, paint);
    }

    private void drawMoonSurface(Canvas canvas, float r, int alpha) {
        // 更白、更简洁的月球，只保留几处易识别的浅灰坑洼。
        float[] craterX = {-0.46f, 0.30f, -0.12f, 0.50f, -0.38f, 0.10f};
        float[] craterY = {-0.22f, -0.48f, 0.30f, 0.20f, 0.53f, -0.02f};
        float[] craterR = {0.18f, 0.13f, 0.16f, 0.11f, 0.10f, 0.075f};
        for (int i = 0; i < craterX.length; i++) {
            float cx = craterX[i] * r;
            float cy = craterY[i] * r;
            float cr = craterR[i] * r;
            paint.setColor(withAlpha(Color.rgb(151, 162, 181), (int) (alpha * 0.32f)));
            canvas.drawCircle(cx + cr * 0.12f, cy + cr * 0.15f, cr, paint);
            stroke.setStrokeWidth(Math.max(0.9f, r * 0.024f));
            stroke.setColor(withAlpha(Color.rgb(252, 253, 255), (int) (alpha * 0.68f)));
            canvas.drawCircle(cx - cr * 0.08f, cy - cr * 0.10f, cr * 0.78f, stroke);
        }
    }

    private void drawMercurySurface(Canvas canvas, float r, int alpha) {
        // 水星：铜金色表面与放射状卡洛里盆地。
        drawCraters(canvas, r, alpha, 2);
        float cx = r * 0.24f;
        float cy = r * 0.16f;
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.022f));
        stroke.setColor(withAlpha(Color.rgb(255, 226, 166), (int) (alpha * 0.72f)));
        for (int i = 0; i < 10; i++) {
            double a = Math.PI * 2.0 * i / 10.0;
            canvas.drawLine(cx + (float) Math.cos(a) * r * 0.20f,
                    cy + (float) Math.sin(a) * r * 0.20f,
                    cx + (float) Math.cos(a) * r * 0.61f,
                    cy + (float) Math.sin(a) * r * 0.61f, stroke);
        }
        paint.setColor(withAlpha(Color.rgb(104, 78, 57), (int) (alpha * 0.86f)));
        canvas.drawCircle(cx, cy, r * 0.19f, paint);
        stroke.setStrokeWidth(Math.max(1f, r * 0.035f));
        stroke.setColor(withAlpha(Color.rgb(247, 203, 128), (int) (alpha * 0.76f)));
        canvas.drawCircle(cx, cy, r * 0.22f, stroke);
    }

    private void drawCraters(Canvas canvas, float r, int alpha, int level) {
        int count = 7 + level * 4;
        for (int i = 0; i < count; i++) {
            double a = i * 2.399963229728653 + level;
            float rr = r * (0.16f + 0.66f * ((i * 43 + 17) % 97) / 97f);
            float x = (float) Math.cos(a) * rr;
            float y = (float) Math.sin(a) * rr;
            float cr = r * (0.045f + ((i * 13) % 7) * 0.012f);
            paint.setColor(withAlpha(Color.BLACK, (int) (alpha * 0.34f)));
            canvas.drawCircle(x + cr * 0.16f, y + cr * 0.20f, cr, paint);
            paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.23f)));
            canvas.drawCircle(x - cr * 0.16f, y - cr * 0.18f, cr * 0.74f, paint);
        }
    }

    private void drawMars(Canvas canvas, float r, int alpha) {
        paint.setColor(withAlpha(Color.rgb(134, 61, 44), (int) (alpha * 0.55f)));
        path.reset();
        path.moveTo(-r, r * 0.12f);
        path.cubicTo(-r * 0.72f, -r * 0.28f, -r * 0.45f, -r * 0.23f, -r * 0.24f, -r * 0.03f);
        path.cubicTo(r * 0.02f, r * 0.18f, r * 0.27f, -r * 0.14f, r * 0.52f, r * 0.02f);
        path.cubicTo(r * 0.80f, r * 0.20f, r * 0.47f, r * 0.55f, r, r * 0.49f);
        path.lineTo(r, r * 0.73f);
        path.cubicTo(r * 0.16f, r * 0.45f, -r * 0.31f, r * 0.75f, -r, r * 0.12f);
        path.close();
        canvas.drawPath(path, paint);
        stroke.setStrokeWidth(r * 0.025f);
        stroke.setColor(withAlpha(Color.rgb(92, 41, 30), (int) (alpha * 0.42f)));
        path.reset();
        path.moveTo(-r * 0.46f, r * 0.04f);
        path.cubicTo(-r * 0.16f, -r * 0.04f, r * 0.15f, r * 0.16f, r * 0.56f, r * 0.10f);
        canvas.drawPath(path, stroke);
        paint.setColor(withAlpha(Color.rgb(248, 224, 199), (int) (alpha * 0.78f)));
        path.reset();
        path.moveTo(-r * 0.68f, -r * 0.80f);
        path.quadTo(-r * 0.15f, -r * 0.69f, r * 0.04f, -r * 0.78f);
        path.quadTo(r * 0.30f, -r * 0.71f, r * 0.60f, -r * 0.85f);
        path.lineTo(r * 0.60f, -r * 1.02f);
        path.lineTo(-r * 0.68f, -r * 1.02f);
        path.close();
        canvas.drawPath(path, paint);
        drawCraters(canvas, r, alpha / 2, 0);
    }

    private void drawVenus(Canvas canvas, float r, int alpha) {
        stroke.setStrokeWidth(r * 0.13f);
        stroke.setColor(withAlpha(Color.rgb(250, 221, 151), (int) (alpha * 0.38f)));
        for (int i = -4; i <= 4; i++) {
            float y = i * r * 0.23f;
            path.reset();
            path.moveTo(-r, y - r * 0.08f);
            path.cubicTo(-r * 0.35f, y + r * 0.18f, r * 0.32f, y - r * 0.18f, r, y + r * 0.06f);
            canvas.drawPath(path, stroke);
        }
    }

    private void drawEarth(Canvas canvas, float r, int alpha) {
        // 海洋分层底色，让地球不再只有两块简单陆地。
        paint.setShader(new LinearGradient(-r * 0.55f, -r, r * 0.72f, r,
                new int[]{withAlpha(Color.rgb(88, 186, 241), (int) (alpha * 0.92f)),
                        withAlpha(Color.rgb(55, 136, 226), alpha),
                        withAlpha(Color.rgb(33, 88, 186), alpha)},
                new float[]{0f, 0.56f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, r * 0.99f, paint);
        paint.setShader(null);

        paint.setColor(withAlpha(Color.rgb(118, 215, 236), (int) (alpha * 0.24f)));
        canvas.drawOval(-r * 0.84f, -r * 0.28f, r * 0.18f, r * 0.18f, paint);
        canvas.drawOval(-r * 0.18f, -r * 0.74f, r * 0.76f, -r * 0.16f, paint);

        // 北美与南美轮廓。
        paint.setColor(withAlpha(Color.rgb(82, 173, 96), (int) (alpha * 0.96f)));
        path.reset();
        path.moveTo(-r * 0.70f, -r * 0.50f);
        path.cubicTo(-r * 0.44f, -r * 0.74f, -r * 0.16f, -r * 0.60f, -r * 0.06f, -r * 0.31f);
        path.cubicTo(r * 0.01f, -r * 0.08f, -r * 0.11f, r * 0.02f, -r * 0.24f, r * 0.12f);
        path.cubicTo(-r * 0.38f, r * 0.22f, -r * 0.29f, r * 0.47f, -r * 0.16f, r * 0.57f);
        path.cubicTo(-r * 0.12f, r * 0.67f, -r * 0.19f, r * 0.79f, -r * 0.29f, r * 0.84f);
        path.cubicTo(-r * 0.48f, r * 0.76f, -r * 0.58f, r * 0.54f, -r * 0.56f, r * 0.34f);
        path.cubicTo(-r * 0.72f, r * 0.06f, -r * 0.84f, -r * 0.26f, -r * 0.70f, -r * 0.50f);
        path.close();
        canvas.drawPath(path, paint);

        // 欧亚大陆与非洲。
        paint.setColor(withAlpha(Color.rgb(92, 182, 94), (int) (alpha * 0.95f)));
        path.reset();
        path.moveTo(r * 0.02f, -r * 0.39f);
        path.cubicTo(r * 0.26f, -r * 0.61f, r * 0.65f, -r * 0.56f, r * 0.80f, -r * 0.20f);
        path.cubicTo(r * 0.86f, -r * 0.05f, r * 0.73f, r * 0.07f, r * 0.57f, r * 0.10f);
        path.cubicTo(r * 0.39f, r * 0.14f, r * 0.28f, r * 0.20f, r * 0.24f, r * 0.35f);
        path.cubicTo(r * 0.21f, r * 0.53f, r * 0.30f, r * 0.71f, r * 0.10f, r * 0.78f);
        path.cubicTo(-r * 0.02f, r * 0.69f, -r * 0.04f, r * 0.49f, r * 0.02f, r * 0.34f);
        path.cubicTo(r * 0.07f, r * 0.17f, -r * 0.07f, r * 0.08f, -r * 0.06f, -r * 0.07f);
        path.cubicTo(-r * 0.04f, -r * 0.18f, r * 0.01f, -r * 0.28f, r * 0.02f, -r * 0.39f);
        path.close();
        canvas.drawPath(path, paint);

        // 阿拉伯、印度、澳洲与零散岛屿。
        paint.setColor(withAlpha(Color.rgb(112, 193, 111), (int) (alpha * 0.92f)));
        canvas.drawOval(r * 0.23f, r * 0.04f, r * 0.42f, r * 0.17f, paint);
        canvas.drawOval(r * 0.36f, r * 0.20f, r * 0.55f, r * 0.34f, paint);
        canvas.drawOval(r * 0.48f, r * 0.52f, r * 0.76f, r * 0.71f, paint);
        canvas.drawCircle(r * 0.69f, r * 0.28f, r * 0.045f, paint);
        canvas.drawCircle(r * 0.58f, -r * 0.06f, r * 0.038f, paint);

        // 深浅两层海岸层次。
        stroke.setStrokeWidth(r * 0.032f);
        stroke.setColor(withAlpha(Color.rgb(45, 124, 65), (int) (alpha * 0.55f)));
        canvas.drawPath(path, stroke);

        // 云层与大气细节。
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeWidth(r * 0.055f);
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.36f)));
        canvas.drawArc(-r * 0.68f, -r * 0.46f, r * 0.22f, -r * 0.06f, 196f, 84f, false, stroke);
        canvas.drawArc(-r * 0.08f, -r * 0.78f, r * 0.80f, -r * 0.30f, 206f, 82f, false, stroke);
        canvas.drawArc(-r * 0.20f, r * 0.00f, r * 0.74f, r * 0.40f, 194f, 92f, false, stroke);
        canvas.drawArc(-r * 0.74f, r * 0.42f, r * 0.08f, r * 0.76f, 210f, 78f, false, stroke);

        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.70f)));
        canvas.drawOval(-r * 0.60f, -r * 1.00f, r * 0.58f, -r * 0.82f, paint);
        canvas.drawOval(-r * 0.48f, r * 0.81f, r * 0.42f, r * 0.99f, paint);

        stroke.setStrokeWidth(r * 0.042f);
        stroke.setColor(withAlpha(Color.rgb(174, 234, 255), (int) (alpha * 0.54f)));
        canvas.drawCircle(0f, 0f, r * 0.97f, stroke);
    }

    private void drawGasBands(Canvas canvas, float r, int alpha, int bandColor, boolean jupiter) {
        stroke.setStrokeCap(Paint.Cap.BUTT);
        for (int i = -5; i <= 5; i++) {
            float y = i * r * 0.18f;
            float thickness = r * (0.075f + ((i + 7) % 3) * 0.025f);
            stroke.setStrokeWidth(thickness);
            int color = i % 2 == 0 ? bandColor : mix(bandColor, Color.WHITE, 0.43f);
            stroke.setColor(withAlpha(color, (int) (alpha * (jupiter ? 0.70f : 0.52f))));
            path.reset();
            path.moveTo(-r, y);
            path.cubicTo(-r * 0.35f, y + r * 0.07f, r * 0.32f, y - r * 0.07f, r, y);
            canvas.drawPath(path, stroke);
        }
        stroke.setStrokeCap(Paint.Cap.ROUND);
        if (jupiter) {
            paint.setColor(withAlpha(Color.rgb(174, 77, 55), (int) (alpha * 0.78f)));
            canvas.drawOval(r * 0.18f, r * 0.22f, r * 0.70f, r * 0.48f, paint);
            stroke.setStrokeWidth(r * 0.035f);
            stroke.setColor(withAlpha(Color.rgb(255, 208, 171), (int) (alpha * 0.55f)));
            canvas.drawOval(r * 0.23f, r * 0.26f, r * 0.65f, r * 0.44f, stroke);
        }
    }

    private void drawSaturnBackRing(Canvas canvas, float r, int alpha) {
        canvas.save();
        canvas.rotate(-13f + animationTime * 8.2f);
        stroke.setStrokeWidth(r * 0.34f);
        stroke.setColor(withAlpha(Color.rgb(87, 64, 184), (int) (alpha * 0.80f)));
        canvas.drawOval(-r * 1.42f, -r * 0.42f, r * 1.42f, r * 0.42f, stroke);
        stroke.setStrokeWidth(r * 0.12f);
        stroke.setColor(withAlpha(Color.rgb(201, 193, 255), (int) (alpha * 0.94f)));
        canvas.drawOval(-r * 1.42f, -r * 0.42f, r * 1.42f, r * 0.42f, stroke);
        canvas.restore();
    }

    private void drawSolarBackRing(Canvas canvas, float r, int alpha) {
        canvas.save();
        canvas.rotate(18f - animationTime * 6.7f);
        stroke.setStrokeWidth(r * 0.30f);
        stroke.setColor(withAlpha(Color.rgb(244, 112, 38), (int) (alpha * 0.62f)));
        canvas.drawOval(-r * 1.49f, -r * 0.43f, r * 1.49f, r * 0.43f, stroke);
        stroke.setStrokeWidth(r * 0.095f);
        stroke.setColor(withAlpha(Color.rgb(255, 238, 128), (int) (alpha * 0.94f)));
        canvas.drawOval(-r * 1.49f, -r * 0.43f, r * 1.49f, r * 0.43f, stroke);
        canvas.restore();
    }

    private void drawSaturnFrontRing(Canvas canvas, float r, int alpha) {
        canvas.save();
        canvas.rotate(-13f + animationTime * 8.2f);
        path.reset();
        path.moveTo(-r * 1.43f, 0f);
        path.cubicTo(-r * 0.84f, r * 0.47f, r * 0.84f, r * 0.47f, r * 1.43f, 0f);
        stroke.setStrokeWidth(r * 0.22f);
        stroke.setColor(withAlpha(Color.rgb(184, 177, 255), (int) (alpha * 0.90f)));
        canvas.drawPath(path, stroke);
        stroke.setStrokeWidth(r * 0.055f);
        stroke.setColor(withAlpha(Color.rgb(61, 45, 148), (int) (alpha * 0.68f)));
        canvas.drawPath(path, stroke);
        canvas.restore();
    }

    private void drawSolarFrontRing(Canvas canvas, float r, int alpha) {
        canvas.save();
        canvas.rotate(18f - animationTime * 6.7f);
        path.reset();
        path.moveTo(-r * 1.50f, 0f);
        path.cubicTo(-r * 0.84f, r * 0.49f, r * 0.84f, r * 0.49f, r * 1.50f, 0f);
        stroke.setStrokeWidth(r * 0.20f);
        stroke.setColor(withAlpha(Color.rgb(255, 190, 57), (int) (alpha * 0.96f)));
        canvas.drawPath(path, stroke);
        stroke.setStrokeWidth(r * 0.045f);
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.72f)));
        canvas.drawPath(path, stroke);
        canvas.restore();
    }

    private void drawSunAura(Canvas canvas, float r, int alpha) {
        paint.setShader(new RadialGradient(0f, 0f, r * 1.43f,
                new int[]{withAlpha(Color.rgb(255, 224, 86), (int) (alpha * 0.38f)),
                        withAlpha(Color.rgb(255, 91, 25), (int) (alpha * 0.12f)),
                        Color.argb(0, 255, 91, 25)},
                new float[]{0.60f, 0.82f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, r * 1.43f, paint);
        paint.setShader(null);
    }

    private void drawSunSurface(Canvas canvas, float r, int alpha) {
        stroke.setStrokeWidth(r * 0.055f);
        for (int i = 0; i < 12; i++) {
            double a = i * 2.399963229728653;
            float rr = r * (0.15f + ((i * 31) % 70) / 100f);
            float x = (float) Math.cos(a) * rr;
            float y = (float) Math.sin(a) * rr;
            stroke.setColor(withAlpha(i % 2 == 0 ? Color.rgb(255, 236, 123) : Color.rgb(211, 84, 24),
                    (int) (alpha * 0.42f)));
            canvas.drawArc(x - r * 0.24f, y - r * 0.12f, x + r * 0.24f, y + r * 0.12f,
                    i * 23f, 150f, false, stroke);
        }
    }

    private void drawFood(Canvas canvas, int level, float r, int alpha) {
        // 以碰撞圆为参照校准可见主体；缩放仅在绘图内生效。
        // 非圆食物保留真实轮廓，避免为填满碰撞圆而添加不相关的圆底。
        canvas.save();
        switch (level) {
            case 1: case 7: case 8: canvas.scale(1.29f, 1.29f); break;
            case 2: canvas.scale(1.27f, 1.45f); break;
            case 3: canvas.scale(1.20f, 1.22f); break;
            case 4: canvas.scale(1.25f, 1.25f); break;
            case 5: canvas.scale(1.29f, 1.08f); break;
            case 6: canvas.scale(1.25f, 1.13f); break;
            case 9: canvas.scale(1.18f, 1.02f); break;
            case 10: canvas.scale(1.17f, 1.17f); break;
            default: break;
        }
        paint.setStyle(Paint.Style.FILL);
        paint.setShader(null);
        switch (level) {
            case 0:
                drawCandy(canvas, r, alpha);
                break;
            case 1:
                drawMacaron(canvas, r, alpha);
                break;
            case 2:
                drawMiniRoundCake(canvas, r, alpha);
                break;
            case 3:
                drawBurger(canvas, r, alpha);
                break;
            case 4:
                drawHotDog(canvas, r, alpha);
                break;
            case 5:
                drawFries(canvas, r, alpha);
                break;
            case 6:
                drawIceCream(canvas, r, alpha);
                break;
            case 7:
                drawRoundCookie(canvas, r, alpha);
                break;
            case 8:
                drawLargeDonut(canvas, r, alpha);
                break;
            case 9:
                drawCake(canvas, r, alpha, true);
                break;
            case 10:
            default:
                drawPizza(canvas, r, alpha);
                break;
        }
        paint.setShader(null);
        canvas.restore();
    }

    private void drawCandy(Canvas canvas, float r, int alpha) {
        paint.setShader(new LinearGradient(-r, -r * 0.55f, -r * 0.40f, r * 0.45f,
                withAlpha(Color.rgb(255, 229, 112), alpha),
                withAlpha(Color.rgb(223, 126, 32), alpha), Shader.TileMode.CLAMP));
        path.reset();
        path.moveTo(-r * 0.64f, -r * 0.28f);
        path.lineTo(-r * 0.97f, -r * 0.30f);
        path.lineTo(-r * 0.89f, 0f);
        path.lineTo(-r * 0.97f, r * 0.30f);
        path.lineTo(-r * 0.64f, r * 0.28f);
        path.close();
        canvas.drawPath(path, paint);
        canvas.save();
        canvas.scale(-1f, 1f);
        canvas.drawPath(path, paint);
        canvas.restore();
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.030f));
        stroke.setColor(withAlpha(Color.rgb(137, 65, 38), (int) (alpha * 0.62f)));
        canvas.drawPath(path, stroke);
        canvas.save();
        canvas.scale(-1f, 1f);
        canvas.drawPath(path, stroke);
        canvas.restore();

        paint.setShader(new LinearGradient(-r * 0.52f, -r * 0.35f, r * 0.52f, r * 0.35f,
                withAlpha(Color.rgb(255, 176, 214), alpha),
                withAlpha(Color.rgb(179, 36, 119), alpha), Shader.TileMode.CLAMP));
        canvas.drawOval(-r * 0.83f, -r * 0.87f, r * 0.83f, r * 0.87f, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1f, r * 0.040f));
        stroke.setColor(withAlpha(Color.rgb(126, 25, 81), (int) (alpha * 0.70f)));
        canvas.drawOval(-r * 0.83f, -r * 0.87f, r * 0.83f, r * 0.87f, stroke);
        stroke.setStrokeWidth(Math.max(1f, r * 0.045f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.72f)));
        canvas.drawArc(-r * 0.87f, -r * 0.31f, r * 0.31f, r * 0.22f,
                205f, 88f, false, stroke);
        stroke.setStrokeWidth(Math.max(0.8f, r * 0.022f));
        stroke.setColor(withAlpha(Color.rgb(255, 244, 183), (int) (alpha * 0.62f)));
        canvas.drawLine(-r * 0.95f, -r * 0.24f, -r * 0.80f, -r * 0.12f, stroke);
        canvas.drawLine(r * 0.95f, -r * 0.24f, r * 0.80f, -r * 0.12f, stroke);
    }

    private void drawMacaron(Canvas canvas, float r, int alpha) {
        // 三分之二侧视：抹茶饼壳、粗糙裙边与奶油夹心都能在小图标里读清。
        path.reset();
        path.moveTo(-r * 0.72f, r * 0.13f);
        path.cubicTo(-r * 0.76f, r * 0.49f, -r * 0.44f, r * 0.73f, 0f, r * 0.73f);
        path.cubicTo(r * 0.44f, r * 0.73f, r * 0.76f, r * 0.49f, r * 0.72f, r * 0.13f);
        path.close();
        paint.setShader(new LinearGradient(0f, r * 0.12f, 0f, r * 0.73f,
                withAlpha(Color.rgb(172, 205, 106), alpha),
                withAlpha(Color.rgb(83, 136, 58), alpha), Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setShader(null);
        stroke.setStrokeWidth(Math.max(1f, r * 0.026f));
        stroke.setColor(withAlpha(Color.rgb(62, 108, 45), (int) (alpha * 0.85f)));
        canvas.drawPath(path, stroke);

        paint.setShader(new LinearGradient(0f, -r * 0.09f, 0f, r * 0.26f,
                withAlpha(Color.rgb(255, 253, 229), alpha),
                withAlpha(Color.rgb(235, 219, 173), alpha), Shader.TileMode.CLAMP));
        canvas.drawRoundRect(-r * 0.72f, -r * 0.10f, r * 0.72f, r * 0.26f,
                r * 0.11f, r * 0.11f, paint);
        paint.setShader(null);
        // 饼足使用小颗粒裙边；上下错开，避免看起来像两条机械直线。
        for (int i = 0; i < 11; i++) {
            float x = -r * 0.64f + i * r * 0.128f;
            float size = r * (0.061f + (i % 3) * 0.009f);
            paint.setColor(withAlpha(Color.rgb(126, 165, 70), alpha));
            canvas.drawOval(x - size, -r * 0.17f, x + size, -r * 0.015f, paint);
            paint.setColor(withAlpha(Color.rgb(158, 193, 90), alpha));
            canvas.drawOval(x - size, r * 0.20f, x + size, r * 0.34f, paint);
        }

        path.reset();
        path.moveTo(-r * 0.74f, -r * 0.12f);
        path.cubicTo(-r * 0.73f, -r * 0.50f, -r * 0.45f, -r * 0.73f, 0f, -r * 0.74f);
        path.cubicTo(r * 0.45f, -r * 0.73f, r * 0.73f, -r * 0.50f, r * 0.74f, -r * 0.12f);
        path.quadTo(0f, r * 0.005f, -r * 0.74f, -r * 0.12f);
        path.close();
        paint.setShader(new LinearGradient(-r * 0.30f, -r * 0.74f, r * 0.40f, 0f,
                new int[]{withAlpha(Color.rgb(230, 243, 173), alpha),
                        withAlpha(Color.rgb(183, 215, 116), alpha),
                        withAlpha(Color.rgb(135, 176, 79), alpha)},
                new float[]{0f, 0.52f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setColor(withAlpha(Color.rgb(91, 134, 53), (int) (alpha * 0.85f)));
        canvas.drawPath(path, stroke);
        paint.setColor(withAlpha(Color.rgb(251, 255, 222), (int) (alpha * 0.62f)));
        canvas.drawOval(-r * 0.42f, -r * 0.58f, -r * 0.12f, -r * 0.44f, paint);
        paint.setColor(withAlpha(Color.rgb(113, 155, 62), (int) (alpha * 0.32f)));
        for (int i = 0; i < 9; i++) {
            float x = r * (-0.45f + ((i * 31) % 89) / 100f);
            float y = r * (-0.37f + ((i * 13) % 19) / 100f);
            canvas.drawCircle(x, y, Math.max(0.65f, r * 0.011f), paint);
        }
    }


    private void drawLargeDonut(Canvas canvas, float r, int alpha) {
        path.reset();
        path.addCircle(0f, 0f, r * 0.74f, Path.Direction.CW);
        path.addCircle(0f, 0f, r * 0.215f, Path.Direction.CCW);
        paint.setShader(new RadialGradient(-r * 0.27f, -r * 0.31f, r * 1.05f,
                withAlpha(Color.rgb(246, 184, 103), alpha),
                withAlpha(Color.rgb(151, 76, 34), alpha), Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1f, r * 0.035f));
        stroke.setColor(withAlpha(Color.rgb(116, 55, 29), (int) (alpha * 0.70f)));
        canvas.drawCircle(0f, 0f, r * 0.735f, stroke);

        // 糖霜边缘稍有起伏，保留甜甜圈本来就应有的圆形而非额外圆底。
        path.reset();
        for (int i = 0; i < 32; i++) {
            double angle = i * Math.PI * 2.0 / 32.0;
            float edge = r * (0.625f + 0.025f * (float) Math.sin(i * 2.35f));
            float x = (float) Math.cos(angle) * edge;
            float y = (float) Math.sin(angle) * edge - r * 0.035f;
            if (i == 0) path.moveTo(x, y); else path.lineTo(x, y);
        }
        path.close();
        path.addCircle(0f, 0f, r * 0.235f, Path.Direction.CCW);
        paint.setShader(new RadialGradient(-r * 0.24f, -r * 0.30f, r,
                withAlpha(Color.rgb(255, 221, 231), alpha),
                withAlpha(Color.rgb(216, 66, 132), alpha), Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.025f));
        stroke.setColor(withAlpha(Color.rgb(118, 48, 67), (int) (alpha * 0.56f)));
        canvas.drawCircle(0f, 0f, r * 0.225f, stroke);
        stroke.setStrokeWidth(Math.max(1f, r * 0.045f));
        for (int i = 0; i < 12; i++) {
            double angle = i * 2.399963229728653;
            float rr = r * (0.34f + (i % 3) * 0.10f);
            float x = (float) Math.cos(angle) * rr;
            float y = (float) Math.sin(angle) * rr;
            stroke.setColor(withAlpha(
                    FOOD_SPRINKLE_COLORS[i % FOOD_SPRINKLE_COLORS.length], alpha));
            canvas.drawLine(x - r * 0.035f, y - r * 0.055f,
                    x + r * 0.035f, y + r * 0.055f, stroke);
        }
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.027f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.66f)));
        canvas.drawArc(-r * 0.50f, -r * 0.54f, r * 0.18f, r * 0.14f,
                205f, 92f, false, stroke);
    }

    private void drawBurger(Canvas canvas, float r, int alpha) {
        // 圆形只保留在碰撞判定中；视觉使用真实的横向汉堡轮廓。
        path.reset();
        path.moveTo(-r * 0.77f, -r * 0.08f);
        path.cubicTo(-r * 0.73f, -r * 0.55f, -r * 0.42f, -r * 0.76f, 0f, -r * 0.78f);
        path.cubicTo(r * 0.42f, -r * 0.76f, r * 0.73f, -r * 0.55f,
                r * 0.77f, -r * 0.08f);
        path.quadTo(0f, r * 0.02f, -r * 0.77f, -r * 0.08f);
        path.close();
        paint.setShader(new LinearGradient(0f, -r * 0.78f, 0f, 0f,
                withAlpha(Color.rgb(255, 221, 132), alpha),
                withAlpha(Color.rgb(196, 105, 39), alpha), Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1f, r * 0.030f));
        stroke.setColor(withAlpha(Color.rgb(123, 63, 28), (int) (alpha * 0.72f)));
        canvas.drawPath(path, stroke);

        // 生菜边缘刻意不规则，避免所有夹层都像几何色块。
        paint.setColor(withAlpha(Color.rgb(77, 145, 49), alpha));
        path.reset();
        path.moveTo(-r * 0.76f, -r * 0.06f);
        for (int i = 0; i <= 8; i++) {
            float x = -r * 0.76f + i * r * 0.19f;
            float y = r * (i % 2 == 0 ? 0.07f : -0.03f);
            path.lineTo(x, y);
        }
        path.lineTo(r * 0.73f, r * 0.15f);
        path.lineTo(-r * 0.73f, r * 0.15f);
        path.close();
        canvas.drawPath(path, paint);

        paint.setColor(withAlpha(Color.rgb(220, 64, 47), alpha));
        canvas.drawRoundRect(-r * 0.68f, r * 0.09f, r * 0.68f, r * 0.25f,
                r * 0.07f, r * 0.07f, paint);
        paint.setColor(withAlpha(Color.rgb(255, 229, 91), alpha));
        path.reset();
        path.moveTo(-r * 0.62f, r * 0.21f);
        path.lineTo(r * 0.62f, r * 0.19f);
        path.lineTo(r * 0.39f, r * 0.43f);
        path.lineTo(-r * 0.63f, r * 0.36f);
        path.close();
        canvas.drawPath(path, paint);

        paint.setShader(new LinearGradient(0f, r * 0.27f, 0f, r * 0.50f,
                withAlpha(Color.rgb(112, 58, 35), alpha),
                withAlpha(Color.rgb(64, 32, 25), alpha), Shader.TileMode.CLAMP));
        canvas.drawRoundRect(-r * 0.71f, r * 0.29f, r * 0.71f, r * 0.52f,
                r * 0.11f, r * 0.11f, paint);
        paint.setShader(null);

        paint.setShader(new LinearGradient(0f, r * 0.47f, 0f, r * 0.72f,
                withAlpha(Color.rgb(239, 159, 67), alpha),
                withAlpha(Color.rgb(174, 82, 31), alpha), Shader.TileMode.CLAMP));
        canvas.drawRoundRect(-r * 0.69f, r * 0.47f, r * 0.69f, r * 0.70f,
                r * 0.14f, r * 0.14f, paint);
        paint.setShader(null);

        stroke.setStrokeWidth(Math.max(0.9f, r * 0.024f));
        stroke.setColor(withAlpha(Color.rgb(117, 58, 28), (int) (alpha * 0.62f)));
        canvas.drawRoundRect(-r * 0.69f, r * 0.47f, r * 0.69f, r * 0.70f,
                r * 0.14f, r * 0.14f, stroke);

        // 芝麻带轻微角度和大小差异。
        paint.setColor(withAlpha(Color.rgb(255, 245, 199), (int) (alpha * 0.94f)));
        for (int i = -3; i <= 3; i++) {
            float x = i * r * 0.17f;
            float y = -r * (0.50f + (i & 1) * 0.10f);
            canvas.drawOval(x - r * 0.027f, y - r * 0.055f,
                    x + r * 0.027f, y + r * 0.055f, paint);
        }

        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.28f)));
        canvas.drawOval(-r * 0.45f, -r * 0.67f, r * 0.02f, -r * 0.54f, paint);
    }

    private void drawMiniRoundCake(Canvas canvas, float r, int alpha) {
        // 第四档改为俯视可辨认的小圆蛋糕，轮廓与圆形碰撞体一致，尺寸判断更直观。
        paint.setShader(new LinearGradient(0f, -r * 0.22f, 0f, r * 0.62f,
                withAlpha(Color.rgb(255, 232, 192), alpha),
                withAlpha(Color.rgb(206, 125, 91), alpha), Shader.TileMode.CLAMP));
        canvas.drawRoundRect(-r * 0.68f, -r * 0.20f, r * 0.68f, r * 0.59f,
                r * 0.23f, r * 0.23f, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1f, r * 0.030f));
        stroke.setColor(withAlpha(Color.rgb(139, 73, 57), (int) (alpha * 0.62f)));
        canvas.drawRoundRect(-r * 0.68f, -r * 0.20f, r * 0.68f, r * 0.59f,
                r * 0.23f, r * 0.23f, stroke);

        paint.setShader(new RadialGradient(-r * 0.24f, -r * 0.34f, r * 0.90f,
                new int[]{
                        withAlpha(Color.rgb(255, 247, 226), alpha),
                        withAlpha(Color.rgb(255, 177, 205), alpha),
                        withAlpha(Color.rgb(206, 72, 139), alpha)
                },
                new float[]{0f, 0.58f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawOval(-r * 0.70f, -r * 0.55f, r * 0.70f, r * 0.20f, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1f, r * 0.032f));
        stroke.setColor(withAlpha(Color.rgb(153, 55, 104), (int) (alpha * 0.70f)));
        canvas.drawOval(-r * 0.70f, -r * 0.55f, r * 0.70f, r * 0.20f, stroke);

        // 奶油花沿圆周排列，中间用莓果建立明确的视觉中心。
        for (int i = 0; i < 8; i++) {
            double angle = i * Math.PI * 2.0 / 8.0;
            float x = (float) Math.cos(angle) * r * 0.43f;
            float y = (float) Math.sin(angle) * r * 0.20f - r * 0.18f;
            paint.setColor(withAlpha(i % 2 == 0
                    ? Color.rgb(255, 247, 224) : Color.rgb(255, 215, 232), alpha));
            canvas.drawCircle(x, y, r * 0.095f, paint);
        }
        paint.setColor(withAlpha(Color.rgb(239, 65, 92), alpha));
        canvas.drawCircle(0f, -r * 0.22f, r * 0.135f, paint);
        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.78f)));
        canvas.drawCircle(-r * 0.038f, -r * 0.265f, r * 0.040f, paint);
        stroke.setStrokeWidth(Math.max(0.8f, r * 0.020f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.52f)));
        canvas.drawArc(-r * 0.55f, -r * 0.47f, r * 0.34f, r * 0.05f,
                205f, 92f, false, stroke);
    }

    private void drawHotDog(Canvas canvas, float r, int alpha) {
        canvas.save();
        canvas.rotate(-12f);
        canvas.scale(1f, 1.48f);
        paint.setShader(new LinearGradient(0f, -r * 0.42f, 0f, r * 0.42f,
                withAlpha(Color.rgb(255, 203, 111), alpha),
                withAlpha(Color.rgb(174, 83, 34), alpha), Shader.TileMode.CLAMP));
        canvas.drawRoundRect(-r * 0.72f, -r * 0.40f, r * 0.72f, r * 0.40f,
                r * 0.32f, r * 0.32f, paint);
        paint.setShader(null);
        paint.setShader(new LinearGradient(0f, -r * 0.20f, 0f, r * 0.20f,
                withAlpha(Color.rgb(221, 88, 64), alpha),
                withAlpha(Color.rgb(122, 31, 34), alpha), Shader.TileMode.CLAMP));
        canvas.drawRoundRect(-r * 0.61f, -r * 0.18f, r * 0.61f, r * 0.18f,
                r * 0.16f, r * 0.16f, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.026f));
        stroke.setColor(withAlpha(Color.rgb(111, 45, 27), (int) (alpha * 0.72f)));
        canvas.drawRoundRect(-r * 0.72f, -r * 0.40f, r * 0.72f, r * 0.40f,
                r * 0.32f, r * 0.32f, stroke);
        stroke.setStrokeWidth(Math.max(1.1f, r * 0.075f));
        stroke.setColor(withAlpha(Color.rgb(255, 219, 57), alpha));
        path.reset();
        path.moveTo(-r * 0.49f, 0f);
        path.cubicTo(-r * 0.28f, -r * 0.16f, -r * 0.12f, r * 0.16f, r * 0.05f, 0f);
        path.cubicTo(r * 0.22f, -r * 0.16f, r * 0.37f, r * 0.16f, r * 0.50f, 0f);
        canvas.drawPath(path, stroke);
        stroke.setStrokeWidth(Math.max(0.8f, r * 0.027f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.48f)));
        canvas.drawArc(-r * 0.48f, -r * 0.14f, r * 0.24f, r * 0.08f,
                205f, 102f, false, stroke);
        canvas.restore();
    }

    private void drawFries(Canvas canvas, float r, int alpha) {
        for (int i = 0; i < FRY_HEIGHTS.length; i++) {
            float x = (i - 2.5f) * r * 0.19f;
            float top = -r * FRY_HEIGHTS[i] / 100f;
            paint.setColor(withAlpha(i % 2 == 0
                    ? Color.rgb(255, 221, 79) : Color.rgb(244, 178, 40), alpha));
            canvas.drawRoundRect(x - r * 0.07f, top, x + r * 0.07f, r * 0.29f,
                    r * 0.035f, r * 0.035f, paint);
            paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.25f)));
            canvas.drawRoundRect(x - r * 0.045f, top + r * 0.025f,
                    x - r * 0.010f, r * 0.22f,
                    r * 0.018f, r * 0.018f, paint);
        }
        // 纸桶最后以前景实色绘制，完整遮住薯条下半段，不再呈现半透明叠色。
        int bucketAlpha = alpha >= 220 ? 255 : alpha;
        path.reset();
        path.moveTo(-r * 0.63f, -r * 0.13f);
        path.lineTo(r * 0.63f, -r * 0.13f);
        path.lineTo(r * 0.47f, r * 0.72f);
        path.lineTo(-r * 0.47f, r * 0.72f);
        path.close();
        paint.setShader(null);
        paint.setColor(withAlpha(Color.rgb(184, 38, 47), bucketAlpha));
        canvas.drawPath(path, paint);
        paint.setShader(new LinearGradient(-r * 0.55f, -r * 0.08f, r * 0.55f, r * 0.72f,
                withAlpha(Color.rgb(242, 72, 62), bucketAlpha),
                withAlpha(Color.rgb(142, 27, 38), bucketAlpha), Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        paint.setColor(withAlpha(Color.rgb(255, 103, 83), bucketAlpha));
        canvas.drawRoundRect(-r * 0.64f, -r * 0.16f, r * 0.64f, -r * 0.035f,
                r * 0.055f, r * 0.055f, paint);
        stroke.setStrokeWidth(Math.max(1f, r * 0.030f));
        stroke.setColor(withAlpha(Color.rgb(112, 24, 35), bucketAlpha));
        canvas.drawPath(path, stroke);
        paint.setColor(withAlpha(Color.rgb(255, 224, 89), alpha));
        canvas.drawCircle(0f, r * 0.34f, r * 0.17f, paint);
        paint.setColor(withAlpha(Color.rgb(209, 57, 49), alpha));
        canvas.drawCircle(0f, r * 0.34f, r * 0.085f, paint);
    }

    private void drawIceCream(Canvas canvas, float r, int alpha) {
        paint.setShader(new LinearGradient(-r * 0.42f, 0f, r * 0.42f, r * 0.78f,
                withAlpha(Color.rgb(234, 163, 83), alpha),
                withAlpha(Color.rgb(132, 62, 31), alpha), Shader.TileMode.CLAMP));
        path.reset();
        path.moveTo(-r * 0.42f, -r * 0.05f);
        path.lineTo(r * 0.42f, -r * 0.05f);
        path.lineTo(0f, r * 0.78f);
        path.close();
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1f, r * 0.028f));
        stroke.setColor(withAlpha(Color.rgb(112, 55, 30), (int) (alpha * 0.64f)));
        canvas.drawPath(path, stroke);
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.025f));
        stroke.setColor(withAlpha(Color.rgb(246, 190, 112), (int) (alpha * 0.70f)));
        for (int i = -2; i <= 2; i++) {
            canvas.drawLine(-r * 0.33f, r * (0.10f + i * 0.12f),
                    r * 0.28f, r * (0.48f + i * 0.08f), stroke);
        }
        paint.setShader(new RadialGradient(-r * 0.39f, -r * 0.35f, r * 0.60f,
                withAlpha(Color.rgb(255, 205, 226), alpha),
                withAlpha(Color.rgb(219, 86, 151), alpha), Shader.TileMode.CLAMP));
        canvas.drawCircle(-r * 0.28f, -r * 0.18f, r * 0.37f, paint);
        paint.setShader(new RadialGradient(r * 0.12f, -r * 0.36f, r * 0.62f,
                withAlpha(Color.rgb(202, 255, 224), alpha),
                withAlpha(Color.rgb(72, 169, 132), alpha), Shader.TileMode.CLAMP));
        canvas.drawCircle(r * 0.27f, -r * 0.17f, r * 0.37f, paint);
        paint.setShader(new RadialGradient(-r * 0.15f, -r * 0.70f, r * 0.63f,
                withAlpha(Color.WHITE, alpha),
                withAlpha(Color.rgb(229, 193, 144), alpha), Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, -r * 0.49f, r * 0.39f, paint);
        paint.setShader(null);
        paint.setColor(withAlpha(Color.rgb(255, 91, 102), alpha));
        canvas.drawCircle(r * 0.05f, -r * 0.79f, r * 0.105f, paint);
        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.62f)));
        canvas.drawCircle(r * 0.015f, -r * 0.825f, r * 0.032f, paint);
    }

    private void drawRoundCookie(Canvas canvas, float r, int alpha) {
        paint.setShader(new RadialGradient(-r * 0.28f, -r * 0.32f, r * 1.08f,
                new int[]{
                        withAlpha(Color.rgb(255, 228, 157), alpha),
                        withAlpha(Color.rgb(224, 159, 69), alpha),
                        withAlpha(Color.rgb(139, 76, 28), alpha)
                },
                new float[]{0f, 0.61f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, r * 0.76f, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1.1f, r * 0.037f));
        stroke.setColor(withAlpha(Color.rgb(119, 61, 24), (int) (alpha * 0.78f)));
        canvas.drawCircle(0f, 0f, r * 0.76f, stroke);

        // 压出的内圈和细小烘烤孔让饼干保持圆形，同时避免像一块单色圆盘。
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.022f));
        stroke.setColor(withAlpha(Color.rgb(255, 231, 172), (int) (alpha * 0.68f)));
        canvas.drawCircle(0f, 0f, r * 0.61f, stroke);
        paint.setColor(withAlpha(Color.rgb(116, 62, 34), alpha));
        for (int i = 0; i < 11; i++) {
            double angle = i * 2.399963229728653;
            float rr = r * (0.12f + (i % 4) * 0.13f);
            float x = (float) Math.cos(angle) * rr;
            float y = (float) Math.sin(angle) * rr;
            float size = r * (0.045f + (i % 3) * 0.010f);
            canvas.drawCircle(x, y, size, paint);
            paint.setColor(withAlpha(Color.rgb(72, 39, 25), (int) (alpha * 0.55f)));
            canvas.drawCircle(x + size * 0.18f, y + size * 0.20f, size * 0.48f, paint);
            paint.setColor(withAlpha(Color.rgb(116, 62, 34), alpha));
        }
        paint.setColor(withAlpha(Color.rgb(255, 244, 204), (int) (alpha * 0.60f)));
        canvas.drawOval(-r * 0.48f, -r * 0.50f, -r * 0.10f, -r * 0.31f, paint);
        drawPores(canvas, r * 0.73f, alpha, Color.rgb(255, 238, 190), 16, 0.008f);
    }

    private void drawCake(Canvas canvas, float r, int alpha, boolean doubleTier) {
        paint.setShader(new LinearGradient(-r * 0.72f, 0f, r * 0.72f, r * 0.16f,
                withAlpha(Color.rgb(255, 243, 215), alpha),
                withAlpha(Color.rgb(220, 155, 108), alpha), Shader.TileMode.CLAMP));
        canvas.drawRoundRect(-r * 0.70f, doubleTier ? r * 0.05f : -r * 0.18f,
                r * 0.70f, r * 0.67f, r * 0.12f, r * 0.12f, paint);
        paint.setShader(null);
        paint.setShader(new LinearGradient(0f, -r * 0.26f, 0f, r * 0.22f,
                withAlpha(Color.rgb(255, 178, 207), alpha),
                withAlpha(Color.rgb(204, 64, 132), alpha), Shader.TileMode.CLAMP));
        canvas.drawRoundRect(-r * 0.72f, doubleTier ? -r * 0.02f : -r * 0.25f,
                r * 0.72f, doubleTier ? r * 0.20f : -r * 0.01f,
                r * 0.12f, r * 0.12f, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1f, r * 0.026f));
        stroke.setColor(withAlpha(Color.rgb(135, 64, 60), (int) (alpha * 0.55f)));
        canvas.drawRoundRect(-r * 0.70f, doubleTier ? r * 0.05f : -r * 0.18f,
                r * 0.70f, r * 0.67f, r * 0.12f, r * 0.12f, stroke);
        if (doubleTier) {
            paint.setShader(new LinearGradient(-r * 0.48f, -r * 0.48f,
                    r * 0.48f, r * 0.05f,
                    withAlpha(Color.rgb(255, 249, 226), alpha),
                    withAlpha(Color.rgb(220, 170, 125), alpha), Shader.TileMode.CLAMP));
            canvas.drawRoundRect(-r * 0.48f, -r * 0.50f, r * 0.48f, r * 0.11f,
                    r * 0.10f, r * 0.10f, paint);
            paint.setShader(null);
            paint.setShader(new LinearGradient(0f, -r * 0.57f, 0f, -r * 0.34f,
                    withAlpha(Color.rgb(224, 183, 252), alpha),
                    withAlpha(Color.rgb(137, 73, 190), alpha), Shader.TileMode.CLAMP));
            canvas.drawRoundRect(-r * 0.50f, -r * 0.56f, r * 0.50f, -r * 0.36f,
                    r * 0.10f, r * 0.10f, paint);
            paint.setShader(null);

            // 两层之间补充奶油珠、糖霜滴落与阴影，层次不再像两个简单色块。
            paint.setColor(withAlpha(Color.rgb(255, 235, 246), alpha));
            for (int i = -5; i <= 5; i++) {
                float x = i * r * 0.118f;
                canvas.drawCircle(x, r * 0.10f, r * 0.044f, paint);
            }
            paint.setColor(withAlpha(Color.rgb(225, 137, 191), (int) (alpha * 0.94f)));
            canvas.drawRoundRect(-r * 0.56f, r * 0.16f, -r * 0.43f, r * 0.34f,
                    r * 0.055f, r * 0.055f, paint);
            canvas.drawRoundRect(r * 0.18f, r * 0.16f, r * 0.31f, r * 0.39f,
                    r * 0.055f, r * 0.055f, paint);
            stroke.setStrokeWidth(Math.max(0.8f, r * 0.018f));
            stroke.setColor(withAlpha(Color.rgb(122, 64, 105), (int) (alpha * 0.46f)));
            canvas.drawLine(-r * 0.43f, r * 0.14f, r * 0.43f, r * 0.14f, stroke);

            // 三支条纹蜡烛与独立火焰，莓果随后覆盖底部，形成前后关系。
            for (int i = -1; i <= 1; i++) {
                float x = i * r * 0.24f;
                int candleColor = i == 0
                        ? Color.rgb(91, 205, 224) : Color.rgb(244, 111, 164);
                paint.setColor(withAlpha(candleColor, alpha));
                canvas.drawRoundRect(x - r * 0.055f, -r * 0.88f,
                        x + r * 0.055f, -r * 0.56f,
                        r * 0.030f, r * 0.030f, paint);
                stroke.setStrokeWidth(Math.max(0.8f, r * 0.020f));
                stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.78f)));
                canvas.drawLine(x - r * 0.045f, -r * 0.78f,
                        x + r * 0.045f, -r * 0.71f, stroke);
                canvas.drawLine(x - r * 0.045f, -r * 0.67f,
                        x + r * 0.045f, -r * 0.60f, stroke);

                path.reset();
                path.moveTo(x, -r * 1.04f);
                path.cubicTo(x - r * 0.10f, -r * 0.94f,
                        x - r * 0.075f, -r * 0.86f, x, -r * 0.85f);
                path.cubicTo(x + r * 0.075f, -r * 0.86f,
                        x + r * 0.10f, -r * 0.94f, x, -r * 1.04f);
                path.close();
                paint.setShader(new LinearGradient(x, -r * 1.04f, x, -r * 0.85f,
                        withAlpha(Color.rgb(255, 248, 145), alpha),
                        withAlpha(Color.rgb(255, 119, 44), alpha), Shader.TileMode.CLAMP));
                canvas.drawPath(path, paint);
                paint.setShader(null);
            }
        }
        paint.setColor(withAlpha(Color.rgb(255, 86, 104), alpha));
        int berries = doubleTier ? 5 : 4;
        for (int i = 0; i < berries; i++) {
            float x = (i - (berries - 1) * 0.5f) * r * 0.25f;
            float y = doubleTier ? -r * 0.58f : -r * 0.28f;
            canvas.drawCircle(x, y, r * 0.075f, paint);
        }
        if (!doubleTier) {
            stroke.setStrokeWidth(Math.max(1f, r * 0.055f));
            stroke.setColor(withAlpha(Color.rgb(94, 199, 222), alpha));
            canvas.drawLine(0f, -r * 0.26f, 0f, -r * 0.70f, stroke);
            paint.setColor(withAlpha(Color.rgb(255, 189, 56), alpha));
            canvas.drawCircle(0f, -r * 0.76f, r * 0.08f, paint);
        }
        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.36f)));
        canvas.drawRoundRect(-r * 0.50f, doubleTier ? r * 0.28f : r * 0.07f,
                -r * 0.42f, r * 0.53f, r * 0.035f, r * 0.035f, paint);
        if (doubleTier) {
            paint.setColor(withAlpha(Color.rgb(255, 218, 103), (int) (alpha * 0.88f)));
            for (int i = -4; i <= 4; i++) {
                float x = i * r * 0.14f;
                canvas.drawCircle(x, r * 0.52f, r * 0.028f, paint);
            }
        }
    }

    private void drawPizza(Canvas canvas, float r, int alpha) {
        paint.setShader(new RadialGradient(-r * 0.30f, -r * 0.34f, r * 1.20f,
                withAlpha(Color.rgb(244, 177, 78), alpha),
                withAlpha(Color.rgb(139, 55, 24), alpha), Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, r * 0.82f, paint);
        paint.setShader(null);
        paint.setShader(new RadialGradient(-r * 0.25f, -r * 0.30f, r,
                withAlpha(Color.rgb(255, 245, 167), alpha),
                withAlpha(Color.rgb(225, 122, 37), alpha), Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, r * 0.69f, paint);
        paint.setShader(null);
        // 融化奶酪形成不完全规则的浅色斑块。
        paint.setColor(withAlpha(Color.rgb(255, 239, 135), (int) (alpha * 0.78f)));
        for (int i = 0; i < 7; i++) {
            double angle = i * 2.399963229728653;
            float rr = r * (0.16f + (i % 3) * 0.15f);
            float x = (float) Math.cos(angle) * rr;
            float y = (float) Math.sin(angle) * rr;
            canvas.drawOval(x - r * 0.10f, y - r * 0.055f,
                    x + r * 0.10f, y + r * 0.055f, paint);
        }
        stroke.setStrokeWidth(Math.max(1f, r * 0.025f));
        stroke.setColor(withAlpha(Color.rgb(179, 99, 36), (int) (alpha * 0.52f)));
        for (int i = 0; i < 6; i++) {
            double angle = i * Math.PI / 3.0;
            canvas.drawLine(0f, 0f, (float) Math.cos(angle) * r * 0.68f,
                    (float) Math.sin(angle) * r * 0.68f, stroke);
        }
        for (int i = 0; i < 12; i++) {
            double angle = i * 2.399963229728653;
            float rr = r * (0.20f + (i % 4) * 0.105f);
            float x = (float) Math.cos(angle) * rr;
            float y = (float) Math.sin(angle) * rr;
            paint.setColor(withAlpha(
                    PIZZA_TOPPING_COLORS[i % PIZZA_TOPPING_COLORS.length], alpha));
            canvas.drawCircle(x, y, r * (i % 3 == 0 ? 0.095f : 0.065f), paint);
            if (i % 3 == 0) {
                paint.setColor(withAlpha(Color.rgb(255, 183, 151), (int) (alpha * 0.48f)));
                canvas.drawCircle(x - r * 0.025f, y - r * 0.025f, r * 0.026f, paint);
            }
        }
        stroke.setStrokeWidth(Math.max(1.2f, r * 0.052f));
        stroke.setColor(withAlpha(Color.rgb(255, 214, 112), alpha));
        canvas.drawCircle(0f, 0f, r * 0.77f, stroke);
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.022f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.52f)));
        canvas.drawArc(-r * 0.72f, -r * 0.72f, r * 0.72f, r * 0.72f,
                205f, 88f, false, stroke);
    }

    private void drawBacteriaAppendages(Canvas canvas, int level, float r, int alpha) {
        int count;
        float baseRadius;
        float endRadius;
        float wave;
        if (level == 2) {
            count = 2;
            baseRadius = 0.48f;
            endRadius = 0.88f;
            wave = 0.11f;
        } else if (level == 3) {
            count = 4;
            baseRadius = 0.54f;
            endRadius = 0.94f;
            wave = 0.13f;
        } else if (level == 6 || level == 7) {
            count = level == 6 ? 6 : 5;
            baseRadius = 0.57f;
            endRadius = 0.94f;
            wave = 0.12f;
        } else if (level == 8 || level == 9) {
            count = level == 8 ? 8 : 10;
            baseRadius = 0.65f;
            endRadius = level == 8 ? 0.91f : 0.97f;
            wave = level == 8 ? 0.065f : 0.085f;
        } else if (level == 10) {
            count = 14;
            baseRadius = 0.44f;
            endRadius = 1.02f;
            wave = 0.16f;
        } else {
            return;
        }

        int primary = ThemeData.primary(ThemeData.ThemeKind.BACTERIA, level);
        int secondary = ThemeData.secondary(ThemeData.ThemeKind.BACTERIA, level);
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeWidth(Math.max(0.8f, r * (level == 10 ? 0.026f : 0.021f)));
        stroke.setColor(withAlpha(mix(primary, Color.WHITE, level >= 9 ? 0.52f : 0.34f),
                (int) (alpha * (level >= 9 ? 0.92f : 0.84f))));

        for (int i = 0; i < count; i++) {
            double anchor = i * Math.PI * 2.0 / count + level * 0.37;
            float cos = (float) Math.cos(anchor);
            float sin = (float) Math.sin(anchor);
            float tangentX = -sin;
            float tangentY = cos;
            float sway = (float) Math.sin(animationTime * (1.55f + level * 0.035f)
                    + i * 1.71f) * r * wave;
            float reverseSway = (float) Math.cos(animationTime * 1.19f + i * 1.23f)
                    * r * wave * 0.55f;

            float startX = cos * r * baseRadius;
            float startY = sin * r * baseRadius;
            float endX = cos * r * endRadius + tangentX * sway;
            float endY = sin * r * endRadius + tangentY * sway;
            path.reset();
            path.moveTo(startX, startY);
            path.cubicTo(
                    cos * r * (baseRadius + 0.14f) + tangentX * sway * 0.45f,
                    sin * r * (baseRadius + 0.14f) + tangentY * sway * 0.45f,
                    cos * r * (endRadius - 0.13f) - tangentX * reverseSway,
                    sin * r * (endRadius - 0.13f) - tangentY * reverseSway,
                    endX, endY);
            canvas.drawPath(path, stroke);

            if (level == 10 && (i & 1) == 0) {
                paint.setColor(withAlpha(i % 4 == 0
                        ? Color.rgb(205, 255, 124) : Color.rgb(93, 255, 226),
                        (int) (alpha * 0.88f)));
                canvas.drawCircle(endX, endY, Math.max(1f, r * 0.028f), paint);
            }
        }

        if (level >= 9) {
            stroke.setStrokeWidth(Math.max(0.7f, r * 0.012f));
            stroke.setColor(withAlpha(mix(secondary, Color.WHITE, 0.60f),
                    (int) (alpha * 0.52f)));
            canvas.drawCircle(0f, 0f, r * (level == 10 ? 0.48f : 0.69f), stroke);
        }
    }

    private void drawBacterium(Canvas canvas, int level, float r, int alpha) {
        int primary = ThemeData.primary(ThemeData.ThemeKind.BACTERIA, level);
        // 和美食一样，细菌只保留圆形物理判定，视觉改为菌体自身的轮廓。
        // 低等级的短纤毛缓存为静态图；高等级触手在 draw() 中低成本逐帧摆动。
        paint.setStyle(Paint.Style.FILL);
        paint.setShader(null);
        drawBacteriaBoundary(canvas, level, r, alpha);
        // 内部结构适量放大，外侧触毛保持原有摆幅与端点。
        r *= level >= 8 ? 1.13f : 1.12f;

        switch (level) {
            case 0:
                drawStaticPili(canvas, r, alpha, 11, 0.48f, 0.72f, primary);
                drawCocci(canvas, r, alpha, 7, primary);
                break;
            case 1:
                drawStaticPili(canvas, r, alpha, 8, 0.51f, 0.77f, primary);
                drawRods(canvas, r, alpha, 3, Color.rgb(228, 255, 157));
                break;
            case 2:
                drawVibrios(canvas, r, alpha);
                break;
            case 3:
                drawSpirillum(canvas, r, alpha);
                break;
            case 4:
                drawStaticPili(canvas, r, alpha, 9, 0.50f, 0.75f, primary);
                drawCocciChain(canvas, r, alpha);
                break;
            case 5:
                drawTetrad(canvas, r, alpha);
                break;
            case 6:
                drawCapsule(canvas, r, alpha);
                break;
            case 7:
                drawStaticPili(canvas, r, alpha, 12, 0.56f, 0.82f, primary);
                drawSporeRods(canvas, r, alpha);
                break;
            case 8:
                drawColony(canvas, r, alpha, false);
                break;
            case 9:
                drawColony(canvas, r, alpha, true);
                break;
            case 10:
            default:
                drawSymbioticStar(canvas, r, alpha);
                break;
        }
        paint.setShader(null);
    }

    private void drawBacteriaBoundary(Canvas canvas, int level, float r, int alpha) {
        // 细胞膜必须把深色背景真正隔开；旧版仅 5%～12% 的透明填充会让菌体像被背景盖住。
        float radius = r * 0.965f;
        int primary = ThemeData.primary(ThemeData.ThemeKind.BACTERIA, level);
        int secondary = ThemeData.secondary(ThemeData.ThemeKind.BACTERIA, level);
        paint.setShader(new RadialGradient(-radius * 0.30f, -radius * 0.34f,
                radius * 1.22f,
                new int[]{
                        withAlpha(mix(primary, Color.WHITE, 0.72f), (int) (alpha * 0.82f)),
                        withAlpha(mix(primary, Color.WHITE, 0.28f), (int) (alpha * 0.90f)),
                        withAlpha(secondary, (int) (alpha * 0.94f))
                },
                new float[]{0f, 0.60f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, radius, paint);
        paint.setShader(null);

        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.020f));
        stroke.setColor(withAlpha(mix(primary, Color.WHITE, 0.54f),
                (int) (alpha * 0.92f)));
        canvas.drawCircle(0f, 0f, radius, stroke);
        stroke.setStrokeWidth(Math.max(0.7f, r * 0.012f));
        stroke.setColor(withAlpha(mix(secondary, Color.WHITE, 0.42f),
                (int) (alpha * 0.68f)));
        float inner = radius * 0.91f;
        canvas.drawArc(-inner, -inner, inner, inner, 198f, 82f, false, stroke);
        canvas.drawArc(-inner, -inner, inner, inner, 18f, 58f, false, stroke);
        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.62f)));
        canvas.drawCircle(-radius * 0.35f, -radius * 0.39f,
                Math.max(0.8f, r * 0.025f), paint);
    }

    private void drawStaticPili(Canvas canvas, float r, int alpha, int count,
                                float baseRadius, float endRadius, int color) {
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeWidth(Math.max(0.7f, r * 0.017f));
        stroke.setColor(withAlpha(mix(color, Color.WHITE, 0.42f), (int) (alpha * 0.80f)));
        for (int i = 0; i < count; i++) {
            double angle = i * Math.PI * 2.0 / count + count * 0.11;
            float cos = (float) Math.cos(angle);
            float sin = (float) Math.sin(angle);
            float bend = (float) Math.sin(i * 1.73f) * r * 0.045f;
            float tangentX = -sin;
            float tangentY = cos;
            path.reset();
            path.moveTo(cos * r * baseRadius, sin * r * baseRadius);
            path.quadTo(cos * r * (baseRadius + endRadius) * 0.5f
                            + tangentX * bend,
                    sin * r * (baseRadius + endRadius) * 0.5f + tangentY * bend,
                    cos * r * endRadius, sin * r * endRadius);
            canvas.drawPath(path, stroke);
        }
    }

    private void drawCocci(Canvas canvas, float r, int alpha, int count, int color) {
        for (int i = 0; i < count; i++) {
            double angle = i * 2.399963229728653;
            float rr = r * (0.18f + (i % 3) * 0.16f);
            float x = (float) Math.cos(angle) * rr;
            float y = (float) Math.sin(angle) * rr;
            paint.setShader(new RadialGradient(x - r * 0.055f, y - r * 0.065f,
                    r * 0.22f,
                    withAlpha(mix(color, Color.WHITE, 0.72f), alpha),
                    withAlpha(mix(color, Color.BLACK, 0.24f), alpha),
                    Shader.TileMode.CLAMP));
            canvas.drawCircle(x, y, r * 0.145f, paint);
            paint.setShader(null);
            stroke.setStrokeWidth(Math.max(0.8f, r * 0.022f));
            stroke.setColor(withAlpha(mix(color, Color.BLACK, 0.38f), (int) (alpha * 0.72f)));
            canvas.drawCircle(x, y, r * 0.145f, stroke);
            paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.52f)));
            canvas.drawCircle(x - r * 0.045f, y - r * 0.050f, r * 0.026f, paint);
        }
    }

    private void drawRods(Canvas canvas, float r, int alpha, int count, int color) {
        for (int i = 0; i < count; i++) {
            canvas.save();
            float x = (i - (count - 1) * 0.5f) * r * 0.42f;
            float y = (i % 2 == 0 ? -1f : 1f) * r * 0.18f;
            canvas.translate(x, y);
            canvas.rotate(-26f + i * 29f);
            paint.setShader(new LinearGradient(-r * 0.30f, -r * 0.10f,
                    r * 0.30f, r * 0.10f,
                    withAlpha(mix(color, Color.WHITE, 0.46f), alpha),
                    withAlpha(mix(color, Color.BLACK, 0.22f), alpha),
                    Shader.TileMode.CLAMP));
            canvas.drawRoundRect(-r * 0.30f, -r * 0.105f,
                    r * 0.30f, r * 0.105f, r * 0.105f, r * 0.105f, paint);
            paint.setShader(null);
            stroke.setStrokeWidth(Math.max(0.8f, r * 0.022f));
            stroke.setColor(withAlpha(mix(color, Color.BLACK, 0.38f),
                    (int) (alpha * 0.68f)));
            canvas.drawRoundRect(-r * 0.30f, -r * 0.105f,
                    r * 0.30f, r * 0.105f, r * 0.105f, r * 0.105f, stroke);
            paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.58f)));
            canvas.drawCircle(-r * 0.16f, -r * 0.025f, r * 0.035f, paint);
            stroke.setStrokeWidth(Math.max(0.7f, r * 0.014f));
            stroke.setColor(withAlpha(mix(color, Color.BLACK, 0.30f),
                    (int) (alpha * 0.46f)));
            path.reset();
            path.moveTo(-r * 0.12f, r * 0.025f);
            path.cubicTo(-r * 0.04f, -r * 0.055f, r * 0.04f, r * 0.075f,
                    r * 0.15f, -r * 0.018f);
            canvas.drawPath(path, stroke);
            canvas.restore();
        }
    }

    private void drawVibrios(Canvas canvas, float r, int alpha) {
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setShader(null);
        stroke.setStrokeWidth(Math.max(2f, r * 0.21f));
        stroke.setColor(withAlpha(Color.rgb(19, 104, 91), (int) (alpha * 0.95f)));
        for (int i = 0; i < 3; i++) {
            float y = (i - 1) * r * 0.38f;
            oval.set(-r * 0.55f, y - r * 0.24f, r * 0.55f, y + r * 0.24f);
            canvas.drawArc(oval, 18f + i * 24f, 136f, false, stroke);
        }
        stroke.setStrokeWidth(Math.max(1.5f, r * 0.145f));
        for (int i = 0; i < 3; i++) {
            float y = (i - 1) * r * 0.38f;
            stroke.setColor(withAlpha(i % 2 == 0
                    ? Color.rgb(182, 255, 227) : Color.rgb(96, 245, 205), alpha));
            oval.set(-r * 0.55f, y - r * 0.24f, r * 0.55f, y + r * 0.24f);
            canvas.drawArc(oval, 18f + i * 24f, 136f, false, stroke);
        }
        stroke.setStrokeWidth(Math.max(0.7f, r * 0.022f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.60f)));
        canvas.drawArc(-r * 0.47f, -r * 0.55f, r * 0.38f, -r * 0.05f,
                198f, 74f, false, stroke);
    }

    private void drawSpirillum(Canvas canvas, float r, int alpha) {
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeWidth(Math.max(2f, r * 0.16f));
        stroke.setColor(withAlpha(Color.rgb(65, 43, 145), (int) (alpha * 0.92f)));
        path.reset();
        path.moveTo(-r * 0.70f, r * 0.33f);
        path.cubicTo(-r * 0.52f, -r * 0.62f, -r * 0.16f, -r * 0.62f, 0f, 0f);
        path.cubicTo(r * 0.16f, r * 0.62f, r * 0.52f, r * 0.62f, r * 0.70f, -r * 0.33f);
        canvas.drawPath(path, stroke);
        stroke.setStrokeWidth(Math.max(1.5f, r * 0.105f));
        stroke.setColor(withAlpha(Color.rgb(221, 208, 255), alpha));
        canvas.drawPath(path, stroke);
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.025f));
        stroke.setColor(withAlpha(Color.rgb(176, 255, 241), (int) (alpha * 0.62f)));
        for (int i = -3; i <= 3; i++) {
            float x = i * r * 0.18f;
            canvas.drawLine(x, -r * 0.18f, x + r * 0.12f, r * 0.18f, stroke);
        }
    }

    private void drawCocciChain(Canvas canvas, float r, int alpha) {
        for (int i = 0; i < 7; i++) {
            float x = (i - 3f) * r * 0.20f;
            float y = (float) Math.sin(i * 0.92f) * r * 0.28f;
            int color = i % 2 == 0
                    ? Color.rgb(255, 189, 226) : Color.rgb(255, 116, 183);
            paint.setShader(new RadialGradient(x - r * 0.040f, y - r * 0.050f,
                    r * 0.20f, withAlpha(mix(color, Color.WHITE, 0.48f), alpha),
                    withAlpha(mix(color, Color.BLACK, 0.20f), alpha),
                    Shader.TileMode.CLAMP));
            canvas.drawCircle(x, y, r * 0.135f, paint);
            paint.setShader(null);
            stroke.setStrokeWidth(Math.max(0.7f, r * 0.020f));
            stroke.setColor(withAlpha(Color.rgb(128, 28, 83), (int) (alpha * 0.58f)));
            canvas.drawCircle(x, y, r * 0.135f, stroke);
        }
    }

    private void drawTetrad(Canvas canvas, float r, int alpha) {
        for (float x : TETRAD_OFFSETS) {
            for (float y : TETRAD_OFFSETS) {
                paint.setShader(new RadialGradient((x - 0.08f) * r, (y - 0.08f) * r,
                        r * 0.34f, withAlpha(Color.rgb(255, 241, 154), alpha),
                        withAlpha(Color.rgb(230, 131, 35), alpha), Shader.TileMode.CLAMP));
                canvas.drawCircle(x * r, y * r, r * 0.27f, paint);
                paint.setShader(null);
                stroke.setStrokeWidth(Math.max(0.8f, r * 0.022f));
                stroke.setColor(withAlpha(Color.rgb(139, 74, 21), (int) (alpha * 0.62f)));
                canvas.drawCircle(x * r, y * r, r * 0.27f, stroke);
            }
        }
        paint.setShader(null);
    }

    private void drawCapsule(Canvas canvas, float r, int alpha) {
        paint.setShader(new LinearGradient(-r * 0.68f, -r * 0.32f,
                r * 0.68f, r * 0.32f,
                withAlpha(Color.rgb(225, 252, 255), alpha),
                withAlpha(Color.rgb(55, 145, 199), alpha),
                Shader.TileMode.CLAMP));
        canvas.drawRoundRect(-r * 0.66f, -r * 0.37f, r * 0.66f, r * 0.37f,
                r * 0.32f, r * 0.32f, paint);
        paint.setShader(null);
        paint.setColor(withAlpha(Color.rgb(47, 151, 203), (int) (alpha * 0.31f)));
        canvas.drawRoundRect(-r * 0.53f, -r * 0.26f, r * 0.53f, r * 0.26f,
                r * 0.22f, r * 0.22f, paint);
        stroke.setStrokeWidth(Math.max(1.2f, r * 0.075f));
        stroke.setColor(withAlpha(Color.rgb(84, 198, 236), alpha));
        canvas.drawRoundRect(-r * 0.54f, -r * 0.27f, r * 0.54f, r * 0.27f,
                r * 0.23f, r * 0.23f, stroke);
        drawCocci(canvas, r * 0.75f, alpha, 6, Color.rgb(56, 155, 213));
    }

    private void drawSporeRods(Canvas canvas, float r, int alpha) {
        drawRods(canvas, r, alpha, 4, Color.rgb(210, 255, 148));
        paint.setColor(withAlpha(Color.rgb(255, 244, 122), alpha));
        for (int i = 0; i < 4; i++) {
            float x = (i - 1.5f) * r * 0.30f;
            float y = (i % 2 == 0 ? -1f : 1f) * r * 0.16f;
            canvas.drawCircle(x, y, r * 0.075f, paint);
        }
    }

    private void drawColony(Canvas canvas, float r, int alpha, boolean fluorescent) {
        int membraneLight = fluorescent ? Color.rgb(93, 255, 224) : Color.rgb(219, 151, 249);
        int membraneDark = fluorescent ? Color.rgb(18, 117, 116) : Color.rgb(84, 37, 143);
        if (fluorescent) {
            buildIrregularBlob(path, r * 0.82f, 11, 0.075f, 1.1f);
            paint.setColor(withAlpha(Color.rgb(105, 255, 211), (int) (alpha * 0.17f)));
            canvas.drawPath(path, paint);
        }
        buildIrregularBlob(path, r * (fluorescent ? 0.72f : 0.70f),
                fluorescent ? 11 : 9, fluorescent ? 0.082f : 0.065f,
                fluorescent ? 0.9f : 0.35f);
        paint.setShader(new RadialGradient(-r * 0.22f, -r * 0.28f, r * 0.94f,
                withAlpha(mix(membraneLight, Color.WHITE, 0.34f),
                        (int) (alpha * (fluorescent ? 0.96f : 0.98f))),
                withAlpha(membraneDark, alpha),
                Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1f, r * (fluorescent ? 0.030f : 0.026f)));
        stroke.setColor(withAlpha(mix(membraneLight, Color.WHITE, 0.38f),
                (int) (alpha * 0.72f)));
        canvas.drawPath(path, stroke);

        int count = fluorescent ? 18 : 14;
        for (int i = 0; i < count; i++) {
            double angle = i * 2.399963229728653;
            float rr = r * (0.10f + 0.48f * ((i * 37) % 101) / 101f);
            float x = (float) Math.cos(angle) * rr;
            float y = (float) Math.sin(angle) * rr;
            int color = fluorescent
                    ? (i % 2 == 0 ? Color.rgb(99, 255, 224) : Color.rgb(204, 255, 112))
                    : (i % 3 == 0 ? Color.rgb(228, 151, 255) : Color.rgb(177, 103, 232));
            if (fluorescent) {
                paint.setColor(withAlpha(color, (int) (alpha * 0.24f)));
                canvas.drawCircle(x, y, r * 0.15f, paint);
            }
            paint.setColor(withAlpha(color, alpha));
            canvas.drawCircle(x, y, r * (0.055f + (i % 4) * 0.012f), paint);
            paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.48f)));
            canvas.drawCircle(x - r * 0.015f, y - r * 0.018f,
                    r * (0.012f + (i % 2) * 0.004f), paint);
        }
        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.30f)));
        canvas.drawOval(-r * 0.43f, -r * 0.50f, -r * 0.04f, -r * 0.34f, paint);
    }

    private void drawSymbioticStar(Canvas canvas, float r, int alpha) {
        // 最大级使用多层不规则膜、共生小体、细胞核与动态触手，避免只是“放大的圆球”。
        buildIrregularBlob(path, r * 0.61f, 13, 0.080f, 0.68f);
        paint.setColor(withAlpha(Color.rgb(106, 255, 211), (int) (alpha * 0.20f)));
        canvas.drawPath(path, paint);

        buildIrregularBlob(path, r * 0.52f, 11, 0.072f, 1.35f);
        paint.setShader(new RadialGradient(-r * 0.19f, -r * 0.23f, r * 0.76f,
                new int[]{
                        withAlpha(Color.rgb(238, 255, 193), alpha),
                        withAlpha(Color.rgb(75, 236, 194), alpha),
                        withAlpha(Color.rgb(24, 111, 107), alpha)
                },
                new float[]{0f, 0.57f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1.2f, r * 0.032f));
        stroke.setColor(withAlpha(Color.rgb(186, 255, 224), (int) (alpha * 0.82f)));
        canvas.drawPath(path, stroke);

        // 环状共生小体，颜色和形状交替。
        for (int i = 0; i < 10; i++) {
            double angle = i * Math.PI * 2.0 / 10.0 + 0.22;
            float x = (float) Math.cos(angle) * r * 0.36f;
            float y = (float) Math.sin(angle) * r * 0.36f;
            canvas.save();
            canvas.translate(x, y);
            canvas.rotate((float) Math.toDegrees(angle));
            int color = i % 2 == 0 ? Color.rgb(218, 255, 123) : Color.rgb(81, 255, 229);
            paint.setShader(new LinearGradient(-r * 0.12f, 0f, r * 0.12f, 0f,
                    withAlpha(mix(color, Color.WHITE, 0.54f), alpha),
                    withAlpha(mix(color, Color.BLACK, 0.18f), alpha),
                    Shader.TileMode.CLAMP));
            canvas.drawRoundRect(-r * 0.13f, -r * 0.052f,
                    r * 0.13f, r * 0.052f, r * 0.050f, r * 0.050f, paint);
            paint.setShader(null);
            canvas.restore();
        }

        paint.setShader(new RadialGradient(-r * 0.055f, -r * 0.075f, r * 0.30f,
                withAlpha(Color.WHITE, alpha),
                withAlpha(Color.rgb(157, 119, 245), alpha), Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, r * 0.225f, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1f, r * 0.025f));
        stroke.setColor(withAlpha(Color.rgb(224, 210, 255), (int) (alpha * 0.88f)));
        canvas.drawCircle(0f, 0f, r * 0.225f, stroke);

        // 核内螺旋与颗粒增加微观层次。
        stroke.setStrokeWidth(Math.max(0.8f, r * 0.018f));
        stroke.setColor(withAlpha(Color.rgb(91, 52, 170), (int) (alpha * 0.72f)));
        path.reset();
        path.moveTo(-r * 0.12f, r * 0.02f);
        path.cubicTo(-r * 0.04f, -r * 0.13f, r * 0.12f, -r * 0.08f,
                r * 0.10f, r * 0.04f);
        path.cubicTo(r * 0.08f, r * 0.13f, -r * 0.04f, r * 0.12f,
                -r * 0.055f, r * 0.055f);
        canvas.drawPath(path, stroke);
        for (int i = 0; i < 8; i++) {
            double angle = i * 2.399963229728653;
            float rr = r * (0.12f + (i % 3) * 0.09f);
            paint.setColor(withAlpha(i % 2 == 0
                    ? Color.rgb(255, 242, 119) : Color.rgb(175, 255, 232),
                    (int) (alpha * 0.88f)));
            canvas.drawCircle((float) Math.cos(angle) * rr,
                    (float) Math.sin(angle) * rr,
                    r * (0.018f + (i % 2) * 0.006f), paint);
        }

        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.42f)));
        canvas.drawOval(-r * 0.34f, -r * 0.39f, -r * 0.08f, -r * 0.26f, paint);
    }

    private void buildIrregularBlob(Path target, float radius, int lobes,
                                    float roughness, float phase) {
        target.reset();
        final int points = 56;
        for (int i = 0; i < points; i++) {
            double angle = i * Math.PI * 2.0 / points;
            float modulation = 1f
                    + (float) Math.sin(angle * lobes + phase) * roughness
                    + (float) Math.sin(angle * (lobes + 3) - phase * 0.73f)
                    * roughness * 0.42f;
            float x = (float) Math.cos(angle) * radius * modulation;
            float y = (float) Math.sin(angle) * radius * modulation;
            if (i == 0) target.moveTo(x, y); else target.lineTo(x, y);
        }
        target.close();
    }

    private void drawWaterDrop(Canvas canvas, int level, float r, int alpha) {
        int primary = ThemeData.primary(ThemeData.ThemeKind.WATER, level);
        int secondary = ThemeData.secondary(ThemeData.ThemeKind.WATER, level);
        paint.setStyle(Paint.Style.FILL);
        paint.setShader(null);
        switch (level) {
            case 0:
                drawWaterBead(canvas, r * 0.95f, alpha, primary, secondary, true);
                break;
            case 1:
                drawWaterBead(canvas, r * 0.95f, alpha, primary, secondary, false);
                paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.62f)));
                canvas.drawCircle(r * 0.28f, r * 0.20f, r * 0.055f, paint);
                break;
            case 2:
                drawSingleDroplet(canvas, r, alpha, primary, secondary);
                break;
            case 3:
                drawSingleDroplet(canvas, r, alpha, primary, secondary);
                break;
            case 4:
                drawPuddleCore(canvas, r, alpha, primary, secondary);
                break;
            case 5:
                drawWaterPond(canvas, r, alpha, primary, secondary);
                break;
            case 6:
                drawWaterBubble(canvas, r * 1.21f, alpha, primary, secondary);
                break;
            case 7:
                drawSingleDroplet(canvas, r, alpha, primary, secondary);
                drawSpringHeart(canvas, r, alpha);
                break;
            case 8:
                drawTidalCrystal(canvas, r, alpha, primary, secondary);
                break;
            case 9:
                drawWaterSplash(canvas, r, alpha, primary, secondary);
                break;
            case 10:
            default:
                drawLargeWaterBubble(canvas, r * 1.08f, alpha, primary, secondary);
                break;
        }
        paint.setShader(null);
    }

    private void drawWaterBead(Canvas canvas, float r, int alpha,
                               int primary, int secondary, boolean dew) {
        float yScale = dew ? 0.98f : 0.99f;
        int middle = dew ? mix(primary, Color.WHITE, 0.70f)
                : mix(primary, Color.WHITE, 0.16f);
        int edge = dew ? mix(secondary, Color.WHITE, 0.52f) : secondary;
        paint.setShader(new RadialGradient(-r * 0.28f, -r * 0.34f, r * 1.24f,
                new int[]{
                        withAlpha(Color.WHITE, (int) (alpha * (dew ? 0.99f : 0.94f))),
                        withAlpha(middle, (int) (alpha * (dew ? 0.97f : 0.90f))),
                        withAlpha(edge, (int) (alpha * (dew ? 0.94f : 0.94f)))
                },
                new float[]{0f, 0.50f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawOval(-r, -r * yScale, r, r * yScale, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1f, r * 0.038f));
        stroke.setColor(withAlpha(dew ? Color.rgb(236, 253, 255)
                        : mix(primary, Color.WHITE, 0.45f),
                (int) (alpha * (dew ? 0.90f : 0.78f))));
        canvas.drawOval(-r, -r * yScale, r, r * yScale, stroke);
        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.72f)));
        canvas.drawOval(-r * 0.48f, -r * 0.51f,
                -r * 0.16f, -r * 0.10f, paint);
        stroke.setStrokeWidth(Math.max(0.8f, r * 0.020f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.58f)));
        canvas.drawArc(-r * 0.60f, -r * 0.47f, r * 0.56f, r * 0.50f,
                16f, 112f, false, stroke);
    }

    private void drawAnimatedPuddleEdge(Canvas canvas, float r, int alpha) {
        // 浅水潭只有一圈偏心的小水纹，岸线本身保持平稳。
        float cycle = animationTime * 0.36f;
        cycle -= (float) Math.floor(cycle);
        float ring = r * (0.09f + cycle * 0.30f);
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeWidth(Math.max(0.7f, r * 0.016f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * (1f - cycle) * 0.68f)));
        canvas.drawArc(-r * 0.12f - ring, -r * 0.08f - ring * 0.66f,
                -r * 0.12f + ring, -r * 0.08f + ring * 0.66f,
                12f, 278f, false, stroke);
    }

    private void drawPuddleCore(Canvas canvas, float r, int alpha,
                                int primary, int secondary) {
        // 近俯视的浅水洼：柔软的不规则边缘、透亮浅底和小卵石。
        // 主体依旧贴近原碰撞圆，不能为画成扁水面而产生大块隐形碰撞区。
        buildSmallPondPath(path, r);
        paint.setShader(new LinearGradient(-r * 0.55f, -r * 0.82f,
                r * 0.48f, r * 0.92f,
                new int[]{withAlpha(Color.rgb(195, 250, 232), alpha),
                        withAlpha(Color.rgb(103, 226, 211), alpha),
                        withAlpha(Color.rgb(43, 174, 184), alpha)},
                new float[]{0f, 0.60f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeWidth(Math.max(1.1f, r * 0.048f));
        stroke.setColor(withAlpha(Color.rgb(41, 143, 145), (int) (alpha * 0.90f)));
        canvas.drawPath(path, stroke);
        stroke.setStrokeWidth(Math.max(0.8f, r * 0.019f));
        stroke.setColor(withAlpha(Color.rgb(229, 255, 231), (int) (alpha * 0.90f)));
        canvas.drawPath(path, stroke);

        // 浅底的两片水光，不使用球面中央的高光团。
        paint.setColor(withAlpha(Color.rgb(228, 255, 228), (int) (alpha * 0.40f)));
        path.reset();
        path.moveTo(-r * 0.72f, -r * 0.24f);
        path.cubicTo(-r * 0.62f, -r * 0.66f, -r * 0.14f, -r * 0.77f, r * 0.26f, -r * 0.57f);
        path.cubicTo(-r * 0.18f, -r * 0.59f, -r * 0.48f, -r * 0.43f, -r * 0.72f, -r * 0.24f);
        path.close();
        canvas.drawPath(path, paint);
        paint.setColor(withAlpha(Color.rgb(194, 248, 214), (int) (alpha * 0.42f)));
        canvas.drawOval(-r * 0.48f, r * 0.36f, r * 0.30f, r * 0.66f, paint);
        drawPondPebble(canvas, r * 0.23f, r * 0.51f, r * 0.13f, alpha, false);
        drawPondPebble(canvas, r * 0.47f, r * 0.37f, r * 0.085f, alpha, false);
        // 一片落在浅水上的小叶，缩略图中也能辨认。
        paint.setColor(withAlpha(Color.rgb(65, 160, 103), alpha));
        path.reset();
        path.moveTo(r * 0.32f, -r * 0.35f);
        path.quadTo(r * 0.30f, -r * 0.67f, r * 0.67f, -r * 0.57f);
        path.quadTo(r * 0.68f, -r * 0.30f, r * 0.32f, -r * 0.35f);
        canvas.drawPath(path, paint);
        stroke.setStrokeWidth(Math.max(0.65f, r * 0.013f));
        stroke.setColor(withAlpha(Color.rgb(205, 242, 153), (int) (alpha * 0.90f)));
        canvas.drawLine(r * 0.34f, -r * 0.37f, r * 0.62f, -r * 0.54f, stroke);
    }

    private void buildSmallPondPath(Path target, float r) {
        target.reset();
        target.moveTo(-r * 0.20f, -r * 0.94f);
        target.cubicTo(r * 0.12f, -r * 1.00f, r * 0.21f, -r * 0.78f, r * 0.50f, -r * 0.78f);
        target.cubicTo(r * 0.91f, -r * 0.80f, r * 1.02f, -r * 0.33f, r * 0.91f, -r * 0.03f);
        target.cubicTo(r * 0.75f, r * 0.21f, r * 1.02f, r * 0.49f, r * 0.61f, r * 0.72f);
        target.cubicTo(r * 0.34f, r * 0.86f, r * 0.22f, r * 0.96f, -r * 0.12f, r * 0.94f);
        target.cubicTo(-r * 0.44f, r * 0.94f, -r * 0.43f, r * 0.71f, -r * 0.69f, r * 0.62f);
        target.cubicTo(-r * 1.00f, r * 0.48f, -r * 0.96f, r * 0.20f, -r * 0.89f, -r * 0.02f);
        target.cubicTo(-r * 1.01f, -r * 0.40f, -r * 0.64f, -r * 0.88f, -r * 0.20f, -r * 0.94f);
        target.close();
    }

    private void drawPondPebble(Canvas canvas, float x, float y, float r, int alpha, boolean shore) {
        paint.setShader(null);
        paint.setColor(withAlpha(shore ? Color.rgb(91, 139, 147) : Color.rgb(79, 169, 154),
                (int) (alpha * 0.88f)));
        canvas.drawOval(x - r, y - r * 0.60f, x + r, y + r * 0.68f, paint);
        paint.setColor(withAlpha(shore ? Color.rgb(193, 216, 203) : Color.rgb(177, 226, 191),
                (int) (alpha * 0.92f)));
        canvas.drawOval(x - r * 0.77f, y - r * 0.60f, x + r * 0.70f, y + r * 0.28f, paint);
    }

    private void buildPuddlePath(Path target, float radiusX, float radiusY,
                                 float roughness, float phase) {
        float sinPhase = (float) Math.sin(phase);
        float cosPhase = (float) Math.cos(phase);
        float phase2 = -phase * 0.73f + 0.41f;
        float sinPhase2 = (float) Math.sin(phase2);
        float cosPhase2 = (float) Math.cos(phase2);
        target.reset();
        for (int i = 0; i < PUDDLE_POINT_COUNT; i++) {
            float wave5 = PUDDLE_SIN_5[i] * cosPhase + PUDDLE_COS_5[i] * sinPhase;
            float wave9 = PUDDLE_SIN_9[i] * cosPhase2 + PUDDLE_COS_9[i] * sinPhase2;
            float modulation = 1f + wave5 * roughness + wave9 * roughness * 0.38f;
            float x = PUDDLE_COS[i] * radiusX * modulation;
            float y = PUDDLE_SIN[i] * radiusY
                    * (1f + wave5 * roughness * 0.52f);
            pondX[i] = x;
            pondY[i] = y;
        }
        int last = PUDDLE_POINT_COUNT - 1;
        target.moveTo((pondX[last] + pondX[0]) * 0.5f,
                (pondY[last] + pondY[0]) * 0.5f);
        for (int i = 0; i < PUDDLE_POINT_COUNT; i++) {
            int next = (i + 1) % PUDDLE_POINT_COUNT;
            target.quadTo(pondX[i], pondY[i],
                    (pondX[i] + pondX[next]) * 0.5f,
                    (pondY[i] + pondY[next]) * 0.5f);
        }
        target.close();
    }

    private void drawSingleDroplet(Canvas canvas, float r, int alpha,
                                   int primary, int secondary) {
        buildDropletPath(path, r);
        paint.setShader(new RadialGradient(-r * 0.26f, -r * 0.28f, r * 1.25f,
                new int[]{
                        withAlpha(Color.WHITE, (int) (alpha * 0.92f)),
                        withAlpha(mix(primary, Color.WHITE, 0.24f), (int) (alpha * 0.88f)),
                        withAlpha(secondary, (int) (alpha * 0.94f))
                },
                new float[]{0f, 0.48f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1f, r * 0.038f));
        stroke.setColor(withAlpha(mix(secondary, Color.WHITE, 0.20f),
                (int) (alpha * 0.76f)));
        canvas.drawPath(path, stroke);
        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.66f)));
        canvas.drawOval(-r * 0.34f, -r * 0.35f, -r * 0.10f, r * 0.10f, paint);
        stroke.setStrokeWidth(Math.max(0.8f, r * 0.022f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.62f)));
        canvas.drawArc(-r * 0.44f, r * 0.08f, r * 0.44f, r * 0.66f,
                18f, 108f, false, stroke);
    }

    private void buildDropletPath(Path target, float r) {
        // 圆润的梨形水珠：保留顶端和曲线，主体占满原有圆形碰撞范围。
        target.reset();
        target.moveTo(0f, -r * 0.98f);
        target.cubicTo(-r * 0.20f, -r * 0.72f,
                -r * 0.83f, -r * 0.68f, -r * 0.93f, -r * 0.10f);
        target.cubicTo(-r * 1.04f, r * 0.47f,
                -r * 0.57f, r * 0.94f, 0f, r * 0.94f);
        target.cubicTo(r * 0.57f, r * 0.94f,
                r * 1.04f, r * 0.47f, r * 0.93f, -r * 0.10f);
        target.cubicTo(r * 0.83f, -r * 0.68f,
                r * 0.20f, -r * 0.72f, 0f, -r * 0.98f);
        target.close();
    }

    private void drawWaterBubble(Canvas canvas, float r, int alpha,
                                 int primary, int secondary) {
        paint.setShader(new RadialGradient(-r * 0.28f, -r * 0.34f, r * 1.16f,
                new int[]{
                        withAlpha(Color.WHITE, (int) (alpha * 0.15f)),
                        withAlpha(Color.rgb(255, 157, 220), (int) (alpha * 0.27f)),
                        withAlpha(Color.rgb(87, 229, 222), (int) (alpha * 0.32f)),
                        withAlpha(mix(secondary, Color.WHITE, 0.28f),
                                (int) (alpha * 0.46f))
                },
                new float[]{0f, 0.39f, 0.72f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, r * 0.79f, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1.2f, r * 0.042f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.74f)));
        canvas.drawCircle(0f, 0f, r * 0.79f, stroke);
        stroke.setStrokeWidth(Math.max(1f, r * 0.031f));
        stroke.setColor(withAlpha(Color.rgb(255, 146, 214), (int) (alpha * 0.76f)));
        canvas.drawArc(-r * 0.75f, -r * 0.75f, r * 0.75f, r * 0.75f,
                190f, 68f, false, stroke);
        stroke.setColor(withAlpha(Color.rgb(77, 231, 223), (int) (alpha * 0.82f)));
        canvas.drawArc(-r * 0.75f, -r * 0.75f, r * 0.75f, r * 0.75f,
                18f, 78f, false, stroke);
        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.82f)));
        canvas.drawOval(-r * 0.49f, -r * 0.54f, -r * 0.16f, -r * 0.24f, paint);
        paint.setColor(withAlpha(Color.rgb(255, 199, 234), (int) (alpha * 0.48f)));
        canvas.drawCircle(r * 0.30f, r * 0.27f, r * 0.090f, paint);
    }

    private void drawWaterPond(Canvas canvas, float r, int alpha,
                               int primary, int secondary) {
        // 大水潭采用深蓝水心、宽浅滩和岩岸，与浅绿的小水洼分开。
        buildPuddlePath(path, r * 0.955f, r * 0.955f, 0.018f, 0.62f);
        paint.setShader(new LinearGradient(0f, -r, r * 0.35f, r,
                withAlpha(Color.rgb(116, 225, 216), alpha),
                withAlpha(Color.rgb(32, 153, 176), alpha), Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeWidth(Math.max(1.3f, r * 0.045f));
        stroke.setColor(withAlpha(Color.rgb(31, 113, 142), alpha));
        canvas.drawPath(path, stroke);
        stroke.setStrokeWidth(Math.max(0.8f, r * 0.018f));
        stroke.setColor(withAlpha(Color.rgb(193, 250, 223), (int) (alpha * 0.92f)));
        canvas.drawPath(path, stroke);

        buildPuddlePath(path, r * 0.78f, r * 0.82f, 0.035f, 0.30f);
        paint.setShader(new RadialGradient(r * 0.15f, r * 0.18f, r * 1.03f,
                new int[]{withAlpha(Color.rgb(18, 89, 156), alpha),
                        withAlpha(Color.rgb(24, 143, 187), alpha),
                        withAlpha(Color.rgb(77, 205, 204), alpha)},
                new float[]{0f, 0.62f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(0.8f, r * 0.017f));
        stroke.setColor(withAlpha(Color.rgb(146, 240, 226), (int) (alpha * 0.48f)));
        canvas.drawPath(path, stroke);
        // 岩岸只占边缘，水面和碰撞边界仍清楚可见。
        drawPondPebble(canvas, -r * 0.62f, -r * 0.61f, r * 0.16f, alpha, true);
        drawPondPebble(canvas, -r * 0.38f, -r * 0.80f, r * 0.11f, alpha, true);
        drawPondPebble(canvas, r * 0.53f, r * 0.66f, r * 0.13f, alpha, true);
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.020f));
        stroke.setColor(withAlpha(Color.rgb(103, 189, 141), alpha));
        path.reset();
        path.moveTo(r * 0.69f, r * 0.51f);
        path.quadTo(r * 0.72f, r * 0.31f, r * 0.63f, r * 0.17f);
        path.moveTo(r * 0.70f, r * 0.51f);
        path.quadTo(r * 0.79f, r * 0.36f, r * 0.85f, r * 0.31f);
        canvas.drawPath(path, stroke);
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.66f)));
        stroke.setStrokeWidth(Math.max(0.8f, r * 0.025f));
        canvas.drawArc(-r * 0.56f, -r * 0.50f, r * 0.56f, r * 0.47f,
                208f, 48f, false, stroke);
    }

    private void drawAnimatedPondRipples(Canvas canvas, float r, int alpha) {
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        for (int i = 0; i < 3; i++) {
            float cycle = animationTime * 0.24f + i / 3f;
            cycle -= (float) Math.floor(cycle);
            float ring = r * (0.10f + cycle * 0.55f);
            oval.set(-ring, -ring * 0.73f + r * 0.08f,
                    ring, ring * 0.73f + r * 0.08f);
            stroke.setStrokeWidth(Math.max(0.8f, r * 0.016f));
            stroke.setColor(withAlpha(Color.rgb(192, 249, 255),
                    (int) (alpha * (1f - cycle) * 0.66f)));
            canvas.drawArc(oval, 8f, 294f, false, stroke);
        }
    }

    private void drawSpringHeart(Canvas canvas, float r, int alpha) {
        path.reset();
        path.moveTo(0f, r * 0.30f);
        path.cubicTo(-r * 0.38f, r * 0.04f, -r * 0.28f, -r * 0.24f, 0f, -r * 0.08f);
        path.cubicTo(r * 0.28f, -r * 0.24f, r * 0.38f, r * 0.04f, 0f, r * 0.30f);
        path.close();
        paint.setColor(withAlpha(Color.rgb(205, 255, 249), (int) (alpha * 0.68f)));
        canvas.drawPath(path, paint);
        stroke.setStrokeWidth(Math.max(0.8f, r * 0.020f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.76f)));
        canvas.drawPath(path, stroke);
    }

    private void drawTidalCrystal(Canvas canvas, float r, int alpha,
                                  int primary, int secondary) {
        canvas.save();
        canvas.scale(1.48f, 1.06f);
        path.reset();
        path.moveTo(0f, -r * 0.91f);
        path.lineTo(-r * 0.58f, -r * 0.13f);
        path.lineTo(-r * 0.43f, r * 0.63f);
        path.lineTo(0f, r * 0.82f);
        path.lineTo(r * 0.43f, r * 0.63f);
        path.lineTo(r * 0.58f, -r * 0.13f);
        path.close();
        paint.setShader(new LinearGradient(-r * 0.52f, -r * 0.64f,
                r * 0.54f, r * 0.72f,
                withAlpha(Color.WHITE, (int) (alpha * 0.92f)),
                withAlpha(secondary, (int) (alpha * 0.95f)), Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);
        stroke.setStrokeWidth(Math.max(1.1f, r * 0.030f));
        stroke.setColor(withAlpha(mix(primary, Color.WHITE, 0.54f),
                (int) (alpha * 0.80f)));
        canvas.drawPath(path, stroke);
        stroke.setStrokeWidth(Math.max(0.8f, r * 0.018f));
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.62f)));
        canvas.drawLine(0f, -r * 0.84f, 0f, r * 0.73f, stroke);
        canvas.drawLine(-r * 0.53f, -r * 0.10f, 0f, r * 0.18f, stroke);
        canvas.drawLine(r * 0.53f, -r * 0.10f, 0f, r * 0.18f, stroke);
        canvas.restore();
    }

    /**
     * 倒数第二级“水花”。主体保持在碰撞圆内，但用向上卷起的水冠、
     * 飞散水珠和底部涟漪打破球形轮廓，合成时一眼就能看出是溅起的水。
     */
    private void drawWaterSplash(Canvas canvas, float r, int alpha,
                                 int primary, int secondary) {
        canvas.save();
        canvas.scale(1.12f, 1.02f);
        paint.setStyle(Paint.Style.FILL);
        paint.setShader(new RadialGradient(-r * 0.20f, -r * 0.12f, r * 1.02f,
                new int[]{
                        withAlpha(Color.WHITE, (int) (alpha * 0.94f)),
                        withAlpha(mix(primary, Color.WHITE, 0.24f), (int) (alpha * 0.95f)),
                        withAlpha(secondary, (int) (alpha * 0.96f))
                },
                new float[]{0f, 0.48f, 1f}, Shader.TileMode.CLAMP));

        path.reset();
        path.moveTo(-r * 0.80f, r * 0.34f);
        path.cubicTo(-r * 0.75f, r * 0.08f, -r * 0.57f, -r * 0.02f,
                -r * 0.45f, -r * 0.12f);
        path.cubicTo(-r * 0.39f, -r * 0.28f, -r * 0.45f, -r * 0.52f,
                -r * 0.29f, -r * 0.60f);
        path.cubicTo(-r * 0.13f, -r * 0.48f, -r * 0.17f, -r * 0.20f,
                -r * 0.05f, -r * 0.10f);
        path.cubicTo(r * 0.01f, -r * 0.39f, r * 0.06f, -r * 0.72f,
                r * 0.24f, -r * 0.79f);
        path.cubicTo(r * 0.42f, -r * 0.62f, r * 0.28f, -r * 0.31f,
                r * 0.38f, -r * 0.12f);
        path.cubicTo(r * 0.49f, -r * 0.30f, r * 0.68f, -r * 0.42f,
                r * 0.78f, -r * 0.28f);
        path.cubicTo(r * 0.83f, -r * 0.08f, r * 0.65f, r * 0.11f,
                r * 0.61f, r * 0.31f);
        path.cubicTo(r * 0.40f, r * 1.06f, -r * 0.47f, r * 1.06f,
                -r * 0.80f, r * 0.34f);
        path.close();
        canvas.drawPath(path, paint);
        paint.setShader(null);

        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeWidth(Math.max(1.2f, r * 0.031f));
        stroke.setColor(withAlpha(mix(primary, Color.WHITE, 0.65f),
                (int) (alpha * 0.84f)));
        canvas.drawPath(path, stroke);

        // 飞起的水珠。位置固定，既有动势又不会每帧闪烁。
        final float[] dropX = {-0.63f, -0.34f, -0.05f, 0.27f, 0.57f, 0.73f};
        final float[] dropY = {-0.42f, -0.73f, -0.88f, -0.68f, -0.55f, -0.08f};
        final float[] dropR = {0.095f, 0.080f, 0.070f, 0.090f, 0.076f, 0.060f};
        for (int i = 0; i < dropX.length; i++) {
            float rr = r * dropR[i];
            paint.setShader(new RadialGradient(-rr * 0.28f, -rr * 0.32f, rr * 1.25f,
                    withAlpha(Color.WHITE, (int) (alpha * 0.96f)),
                    withAlpha(i % 2 == 0 ? primary : mix(primary, Color.WHITE, 0.18f),
                            (int) (alpha * 0.92f)), Shader.TileMode.CLAMP));
            canvas.drawOval(r * dropX[i] - rr, r * dropY[i] - rr * 1.14f,
                    r * dropX[i] + rr, r * dropY[i] + rr * 1.14f, paint);
        }
        paint.setShader(null);

        // 底部的明亮涟漪让水花仍有“落入水面”的重量感。
        for (int i = 0; i < 3; i++) {
            float ringX = r * (0.31f + i * 0.15f);
            float ringY = ringX * 0.28f;
            oval.set(-ringX, r * 0.23f - ringY, ringX, r * 0.23f + ringY);
            stroke.setStrokeWidth(Math.max(0.8f, r * (0.020f - i * 0.002f)));
            stroke.setColor(withAlpha(i == 0 ? Color.WHITE : Color.rgb(154, 239, 255),
                    (int) (alpha * (0.68f - i * 0.14f))));
            canvas.drawOval(oval, stroke);
        }
        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.66f)));
        canvas.drawOval(-r * 0.47f, -r * 0.06f, -r * 0.18f, r * 0.09f, paint);
        canvas.restore();
    }

    /**
     * 最高级“大水泡”。结构继承普通泡泡的通透感，但改成冷蓝、淡紫配色，
     * 外圈更大、内层更多，让它既属于同一系列又能清楚区分等级。
     */
    private void drawLargeWaterBubble(Canvas canvas, float r, int alpha,
                                      int primary, int secondary) {
        float bubbleR = r * 0.88f;
        paint.setStyle(Paint.Style.FILL);
        paint.setShader(new RadialGradient(-r * 0.31f, -r * 0.36f, r * 1.23f,
                new int[]{
                        withAlpha(Color.WHITE, (int) (alpha * 0.18f)),
                        withAlpha(Color.rgb(157, 239, 255), (int) (alpha * 0.27f)),
                        withAlpha(primary, (int) (alpha * 0.34f)),
                        withAlpha(secondary, (int) (alpha * 0.50f))
                },
                new float[]{0f, 0.34f, 0.70f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawCircle(0f, 0f, bubbleR, paint);
        paint.setShader(null);

        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeWidth(Math.max(1.5f, r * 0.047f));
        stroke.setColor(withAlpha(Color.rgb(235, 250, 255), (int) (alpha * 0.86f)));
        canvas.drawCircle(0f, 0f, bubbleR, stroke);

        stroke.setStrokeWidth(Math.max(1f, r * 0.030f));
        stroke.setColor(withAlpha(Color.rgb(139, 166, 255), (int) (alpha * 0.82f)));
        canvas.drawArc(-bubbleR, -bubbleR, bubbleR, bubbleR,
                188f, 72f, false, stroke);
        stroke.setColor(withAlpha(Color.rgb(116, 239, 250), (int) (alpha * 0.86f)));
        canvas.drawArc(-bubbleR, -bubbleR, bubbleR, bubbleR,
                13f, 84f, false, stroke);

        // 最高级大水泡保留内部薄膜层次；这里不是普通泡泡的水面波纹。
        stroke.setStrokeWidth(Math.max(0.9f, r * 0.018f));
        stroke.setColor(withAlpha(Color.rgb(207, 220, 255), (int) (alpha * 0.42f)));
        canvas.drawCircle(r * 0.035f, r * 0.045f, r * 0.62f, stroke);
        stroke.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.34f)));
        canvas.drawArc(-r * 0.56f, -r * 0.53f, r * 0.57f, r * 0.60f,
                218f, 128f, false, stroke);

        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.88f)));
        canvas.drawOval(-r * 0.57f, -r * 0.61f, -r * 0.18f, -r * 0.27f, paint);
        paint.setColor(withAlpha(Color.rgb(191, 207, 255), (int) (alpha * 0.52f)));
        canvas.drawCircle(r * 0.34f, r * 0.31f, r * 0.105f, paint);
        paint.setColor(withAlpha(Color.WHITE, (int) (alpha * 0.72f)));
        canvas.drawCircle(r * 0.47f, -r * 0.17f, r * 0.047f, paint);
    }

    private static int withAlpha(int color, int alpha) {
        return Color.argb(Math.max(0, Math.min(255, alpha)),
                Color.red(color), Color.green(color), Color.blue(color));
    }

    private static int mix(int a, int b, float t) {
        float u = Math.max(0f, Math.min(1f, t));
        return Color.rgb(
                (int) (Color.red(a) * (1f - u) + Color.red(b) * u),
                (int) (Color.green(a) * (1f - u) + Color.green(b) * u),
                (int) (Color.blue(a) * (1f - u) + Color.blue(b) * u));
    }
}
''',

    # app/src/main/java/com/qili/wondermerge/GameView.java
    'app/src/main/java/com/qili/wondermerge/GameView.java': r'''package com.qili.wondermerge;

import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.DashPathEffect;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.os.Build;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.view.MotionEvent;
import android.view.View;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

final class GameView extends View {
    private enum ScreenState { MENU, GAME }

    private static final Typeface FONT_NORMAL =
            Typeface.create("sans-serif", Typeface.NORMAL);
    private static final Typeface FONT_BOLD =
            Typeface.create("sans-serif", Typeface.BOLD);
    private static final ThemeData.ThemeKind[] THEMES = ThemeData.ThemeKind.values();
    private static final ThemeData.GameMode[] MODES = ThemeData.GameMode.values();
    private static final int[] CANDY_OUTLINE_COLORS = {
            Color.rgb(255, 86, 156), Color.rgb(255, 214, 72),
            Color.rgb(83, 210, 224), Color.rgb(169, 108, 244)
    };
    private static final int[] FOOD_CONFETTI_COLORS = {
            Color.rgb(237, 78, 135), Color.rgb(255, 204, 56),
            Color.rgb(74, 193, 211), Color.rgb(139, 94, 220)
    };
    private static final float[] WATER_TORNADO_BURST_TIMES = {1.05f, 1.58f, 2.13f};
    private static final float[] WATER_TORNADO_BURST_STRENGTHS = {0.88f, 0.58f, 0.39f};
    private static final float TIDE_CYCLE_SECONDS = 60f;
    // 速度降低 15% 等价于各段用时乘以 1 / 0.85，而不是简单乘以 1.15。
    private static final float AI_PACE_SCALE = 1f / 0.85f;
    // 以常见的 20:9 竖屏为公平基准；基准警戒线在旧位置基础上下移 1%。
    private static final float FAIR_REFERENCE_SCREEN_ASPECT = 20f / 9f;
    private static final float WARNING_BASELINE_DOWN_RATIO = 0.01f;
    private static final float MIN_WARNING_TOP_GAP_DP = 18f;
    private static final float REPLAY_STEP = 1f / 60f;
    private static final int REPLAY_SEEK_STEPS_PER_FRAME = 64;
    private static final long REPLAY_SEEK_BUDGET_NANOS = 4_000_000L;
    private static final float SIMULATION_STEP = 1f / 120f;
    private static final int REPLAY_EVENT_DROP = 0;
    private static final int REPLAY_EVENT_REMOVE = 1;
    private static final int REPLAY_EVENT_SETTINGS = 2;

    private static final class ReplayEvent {
        final float time;
        final int type;
        final int level;
        final float x;
        final float y;
        float rawX = Float.NaN;
        float rawY = Float.NaN;
        float recordedLeft;
        float recordedTop;
        float recordedWidth;
        float recordedHeight;

        ReplayEvent(float time, int type, int level, float x, float y) {
            this.time = Math.max(0f, time);
            this.type = type;
            this.level = level;
            this.x = x;
            this.y = y;
        }

        JSONObject toJson() throws JSONException {
            JSONObject object = new JSONObject();
            object.put("t", time);
            object.put("k", type);
            object.put("l", level);
            object.put("x", x);
            object.put("y", y);
            if (!Float.isNaN(rawX)) {
                object.put("px", rawX);
                object.put("py", rawY);
                object.put("left", recordedLeft);
                object.put("top", recordedTop);
                object.put("w", recordedWidth);
                object.put("h", recordedHeight);
            }
            return object;
        }

        static ReplayEvent fromJson(JSONObject object) {
            if (object == null) return null;
            ReplayEvent event = new ReplayEvent((float) object.optDouble("t", 0.0),
                    object.optInt("k", REPLAY_EVENT_DROP), object.optInt("l", 0),
                    (float) object.optDouble("x", 0.5),
                    (float) object.optDouble("y", 0.5));
            event.rawX = (float) object.optDouble("px", Double.NaN);
            event.rawY = (float) object.optDouble("py", Double.NaN);
            event.recordedLeft = (float) object.optDouble("left", 0);
            event.recordedTop = (float) object.optDouble("top", 0);
            event.recordedWidth = (float) object.optDouble("w", 0);
            event.recordedHeight = (float) object.optDouble("h", 0);
            return event;
        }
    }

    private static final class ReplayRecord {
        long seed;
        int version = 2;
        float duration;
        int score;
        boolean tide;
        boolean wormhole;
        boolean candy;
        boolean bacteria;
        boolean tornado;
        final ArrayList<ReplayEvent> events = new ArrayList<>();

        String encode() {
            try {
                JSONObject root = new JSONObject();
                root.put("v", version);
                root.put("seed", seed);
                root.put("duration", duration);
                root.put("score", score);
                root.put("tide", tide);
                root.put("wormhole", wormhole);
                root.put("candy", candy);
                root.put("bacteria", bacteria);
                root.put("tornado", tornado);
                JSONArray array = new JSONArray();
                for (ReplayEvent event : events) array.put(event.toJson());
                root.put("events", array);
                return root.toString();
            } catch (JSONException exception) {
                return null;
            }
        }

        static ReplayRecord decode(String encoded) {
            if (encoded == null || encoded.isEmpty()) return null;
            try {
                JSONObject root = new JSONObject(encoded);
                ReplayRecord record = new ReplayRecord();
                record.version = root.optInt("v", 1);
                record.seed = root.optLong("seed", 0L);
                record.duration = Math.max(0f, (float) root.optDouble("duration", 0.0));
                record.score = Math.max(0, root.optInt("score", 0));
                record.tide = root.optBoolean("tide", true);
                record.wormhole = root.optBoolean("wormhole", true);
                record.candy = root.optBoolean("candy", true);
                record.bacteria = root.optBoolean("bacteria", true);
                record.tornado = root.optBoolean("tornado", true);
                JSONArray array = root.optJSONArray("events");
                if (array != null) {
                    for (int i = 0; i < array.length(); i++) {
                        ReplayEvent event = ReplayEvent.fromJson(array.optJSONObject(i));
                        if (event != null) record.events.add(event);
                    }
                }
                if (record.seed == 0L || record.duration <= 0f || record.events.isEmpty()) return null;
                return record;
            } catch (JSONException exception) {
                return null;
            }
        }
    }

    private static final class ScorePopup {
        float x;
        float y;
        float life;
        final float maxLife;
        final String text;
        final boolean announcement;

        ScorePopup(float x, float y, int score) {
            this(x, y, "+" + score, 0.85f, false);
        }

        ScorePopup(float x, float y, String text, float life, boolean announcement) {
            this.x = x;
            this.y = y;
            this.text = text;
            this.life = life;
            this.maxLife = life;
            this.announcement = announcement;
        }
    }

    private static final class AmbientFish {
        float x;
        float y;
        float speed;
        float size;
        float phase;
        float life;
        float maxLife;
        int direction;
        int color;
    }

    private static final class WaterMergeEffect {
        final float x;
        final float y;
        final float maxLife;
        final int level;
        float life;

        WaterMergeEffect(float x, float y, int level) {
            this.x = x;
            this.y = y;
            this.level = level;
            this.maxLife = 0.78f + Math.min(10, level) * 0.035f;
            this.life = maxLife;
        }
    }

    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.DITHER_FLAG);
    private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.DITHER_FLAG);
    // 球场底色使用完全独立的画笔，绝不与粒子、文字或动画透明度共用状态。
    private final Paint containerPaint = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.DITHER_FLAG);
    private final Path path = new Path();
    private final RectF tempRect = new RectF();
    private final OrbRenderer orbRenderer = new OrbRenderer();
    private final GameWorld world = new GameWorld();
    private final SharedPreferences preferences;
    private final ArrayList<ScorePopup> scorePopups = new ArrayList<>();
    private final ArrayList<WaterMergeEffect> waterMergeEffects = new ArrayList<>(10);
    private final GameWorld.StateRandom random = new GameWorld.StateRandom();
    private final ExecutorService aiExecutor = Executors.newSingleThreadExecutor(runnable -> {
        Thread worker = new Thread(runnable, "wonder-merge-ai");
        worker.setPriority(Math.max(Thread.MIN_PRIORITY, Thread.NORM_PRIORITY - 1));
        return worker;
    });
    private Future<Float> aiPlanFuture;
    private volatile int aiPlanGeneration;

    private final RectF[] themeRects = makeRects(THEMES.length);
    private final RectF[] modeRects = {new RectF(), new RectF()};
    private final RectF startRect = new RectF();
    private final RectF aiTitleRect = new RectF();
    private final RectF effectRect = new RectF();
    private final RectF audioRect = new RectF();
    private final RectF mergeSoundRect = new RectF();
    private final RectF dropSoundRect = new RectF();
    private final RectF blessingRect = new RectF();
    private final RectF backRect = new RectF();
    private final RectF restartRect = new RectF();
    private final RectF guideRect = new RectF();
    private final RectF overlayRestartRect = new RectF();
    private final RectF overlayMenuRect = new RectF();
    private final RectF confirmYesRect = new RectF();
    private final RectF confirmNoRect = new RectF();
    private final RectF menuReplayRect = new RectF();
    private final RectF replayProgressRect = new RectF();
    private final RectF replayPauseRect = new RectF();

    private final GameAudio gameAudio;
    private final Vibrator vibrator;

    // 背景和复杂球体都只在尺寸/主题变化时重新栅格化，避免每帧创建大量渐变对象。
    private Bitmap backgroundCache;
    private ThemeData.ThemeKind backgroundTheme;
    private boolean backgroundMenu;
    private DashPathEffect warningDash;
    private DashPathEffect guideDash;

    private ScreenState screenState = ScreenState.MENU;
    private ThemeData.ThemeKind selectedTheme = ThemeData.ThemeKind.FRUIT;
    private ThemeData.GameMode selectedMode = ThemeData.GameMode.RANDOM;

    private boolean running = true;
    private boolean aiMode;
    private boolean aiSelectionMode;
    private int aiTitleTapCount;
    private long aiLastTitleTapTime;
    private int aiMotionPhase;
    private float aiMotionTimer;
    private float aiMoveDuration;
    private float aiStartX;
    private float aiTargetX;
    private boolean aiming;
    private boolean readyToDrop;
    private boolean bestSaved;
    private boolean guideEnabled = false;
    private boolean restartConfirmVisible;
    private boolean tideEnabled = true;
    private boolean wormholeEnabled = true;
    private boolean candyBlessingEnabled = true;
    private boolean bacteriaDivisionEnabled = true;
    private boolean waterTornadoEnabled = true;
    private boolean mergeSoundEnabled = true;
    private boolean dropSoundEnabled = true;
    private boolean candyBlessingArmed;
    private long lastFrameNanos;
    private float density;
    private float screenW;
    private float screenH;
    private float worldLeft;
    private float worldRight;
    private float worldTop;
    private float worldBottom;
    private float warningLine;
    private float heldX;
    private int currentLevel;
    private int nextLevel;
    private float nextReadyDelay;
    private float tideClock;
    // 与潮汐开关无关的视觉时钟，保证关闭潮汐后水母仍保持生命动画。
    private float visualClock;
    private float wormholeCountdown;
    private float waterTornadoCountdown;
    private boolean waterTornadoActive;
    private float waterTornadoAge;
    private float waterTornadoX;
    private int waterTornadoDirection = 1;
    private int waterTornadoBurstCount;
    private float fishCountdown;
    private float autosaveCountdown;
    private int currentBest;
    private int candyBlessingCount;
    private AmbientFish ambientFish;

    // 最高分回放只记录玩家输入与随机种子，不录制视频帧，正常游玩时开销几乎只是一条短事件。
    private final ArrayList<ReplayEvent> runReplayEvents = new ArrayList<>();
    private long runSeed;
    private float runElapsed;
    private float liveAccumulator;
    private int runReplayVersion = 3;
    private int runInitialEffectFlags;
    private int encodedEventCount = -1;
    private String encodedEventCache = "[]";
    private String cachedReplayJson;
    private ReplayRecord cachedReplayRecord;
    private long cacheRetryAfter;
    private boolean disposed;
    private int activePointerId = -1;
    private float frameDelta;
    private int shownScore = -1;
    private String scoreLabel = "0";
    private int shownBest = -1;
    private String bestLabel = "";
    private int shownModeKey = -1;
    private String modeLabelCache = "";
    private boolean runReplayRecordable;
    private boolean replayMode;
    private boolean replayPaused;
    private boolean replayDragging;
    private boolean replaySeeking;
    private boolean replayPausedBeforeSeek;
    private float replayClock;
    private float replayAccumulator;
    private float replaySeekTarget;
    private float replayDragTarget;
    private int replayEventIndex;
    private ReplayRecord replayRecord;
    private boolean replaySettingsSaved;
    private boolean savedTideEnabled;
    private boolean savedWormholeEnabled;
    private boolean savedCandyBlessingEnabled;
    private boolean savedBacteriaDivisionEnabled;
    private boolean savedWaterTornadoEnabled;

    GameView(Context context) {
        super(context);
        density = getResources().getDisplayMetrics().density;
        preferences = context.getSharedPreferences("wonder_merge_scores", Context.MODE_PRIVATE);
        int savedTheme = Math.max(0, Math.min(THEMES.length - 1,
                preferences.getInt("selected_theme", ThemeData.ThemeKind.FRUIT.ordinal())));
        int savedMode = Math.max(0, Math.min(MODES.length - 1,
                preferences.getInt("selected_mode", ThemeData.GameMode.RANDOM.ordinal())));
        selectedTheme = THEMES[savedTheme];
        selectedMode = MODES[savedMode];
        tideEnabled = preferences.getBoolean("effect_tide", true);
        wormholeEnabled = preferences.getBoolean("effect_wormhole", true);
        candyBlessingEnabled = preferences.getBoolean("effect_candy_blessing", true);
        bacteriaDivisionEnabled = preferences.getBoolean("effect_bacteria_division", true);
        waterTornadoEnabled = preferences.getBoolean("effect_water_tornado", true);
        mergeSoundEnabled = preferences.getBoolean("sound_merge", true);
        dropSoundEnabled = preferences.getBoolean("sound_drop", true);
        vibrator = (Vibrator) context.getSystemService(Context.VIBRATOR_SERVICE);
        gameAudio = new GameAudio(context);
        gameAudio.setSoundEnabled(mergeSoundEnabled, dropSoundEnabled);
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeJoin(Paint.Join.ROUND);
        setWillNotDraw(false);
        setFocusable(true);
        setClickable(true);
    }

    @Override
    protected void onSizeChanged(int w, int h, int oldw, int oldh) {
        screenW = w;
        screenH = h;
        density = getResources().getDisplayMetrics().density;
        clearBackgroundCache();
        orbRenderer.clearCache();
        warningDash = new DashPathEffect(new float[]{dp(8f), dp(7f)}, 0f);
        guideDash = new DashPathEffect(new float[]{dp(4f), dp(6f)}, 0f);
        calculateWorldBounds();
        if (heldX == 0f) heldX = screenW * 0.5f;
    }

    private void calculateWorldBounds() {
        float baseSide = dp(13f);
        worldTop = dp(116f);
        worldBottom = screenH - dp(18f);

        // 先在 20:9 参考屏上复现旧警戒线，再下移参考场地高度的 1%。
        // 随后保持“警戒线到底部的有效高度 / 场地宽度”不变，
        // 这样长屏不会因为额外高度而多获得明显的堆叠空间。
        float naturalWorldWidth = Math.max(dp(240f), screenW - baseSide * 2f);
        float referenceScreenHeight = screenW * FAIR_REFERENCE_SCREEN_ASPECT;
        float referenceWorldHeight = Math.max(dp(260f),
                referenceScreenHeight - worldTop - dp(18f));
        float referenceWarningOffset = Math.min(dp(102f),
                referenceScreenHeight * 0.115f);
        float referenceWarningLine = worldTop + referenceWarningOffset
                + referenceWorldHeight * WARNING_BASELINE_DOWN_RATIO;
        float referencePlayableHeight = Math.max(dp(260f),
                referenceScreenHeight - dp(18f) - referenceWarningLine);
        float fairPlayableRatio = referencePlayableHeight
                / Math.max(1f, naturalWorldWidth);

        // 普通 18:9～21:9 手机保持原场地宽度，只上下调整警戒线。
        // 极短屏若放不下同等比例，则居中收窄场地，避免警戒线挤进顶部 UI。
        float minWarningLine = worldTop + dp(MIN_WARNING_TOP_GAP_DP);
        float widthThatFits = (worldBottom - minWarningLine)
                / Math.max(0.1f, fairPlayableRatio);
        float minimumWorldWidth = Math.min(dp(240f), naturalWorldWidth);
        float fairWorldWidth = clamp(widthThatFits, minimumWorldWidth, naturalWorldWidth);
        worldLeft = (screenW - fairWorldWidth) * 0.5f;
        worldRight = worldLeft + fairWorldWidth;
        warningLine = worldBottom - fairWorldWidth * fairPlayableRatio;
        warningLine = Math.max(minWarningLine, warningLine);

        world.setTheme(selectedTheme);
        world.configure(worldLeft, worldRight, worldTop, worldBottom, warningLine);
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        // 每帧从确定的画笔状态开始，避免 Shader/PathEffect 跨绘制阶段残留造成闪色。
        paint.setStyle(Paint.Style.FILL);
        paint.setShader(null);
        paint.setAlpha(255);
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setAlpha(255);
        long now = System.nanoTime();
        float dt = lastFrameNanos == 0L ? 0f : (now - lastFrameNanos) / 1_000_000_000f;
        lastFrameNanos = now;
        dt = running ? clamp(dt, 0f, 0.05f) : 0f;
        frameDelta = dt;

        if (screenState == ScreenState.GAME) {
            if (!restartConfirmVisible) {
                if (replayMode) {
                    updateReplay(dt);
                } else {
                    liveAccumulator += dt;
                    int steps = 0;
                    while (liveAccumulator + 0.0000001f >= SIMULATION_STEP && steps < 6) {
                        updateGame(SIMULATION_STEP);
                        liveAccumulator = Math.max(0f, liveAccumulator - SIMULATION_STEP);
                        steps++;
                    }
                }
            }
            drawGame(canvas);
        } else {
            drawMenu(canvas);
        }

        // 菜单和已静止的结算页不再空转 60 FPS；游戏中才维持逐帧更新。
        boolean needsAnimation = screenState == ScreenState.GAME && !restartConfirmVisible
                && (replayMode ? (replaySeeking || (!replayPaused && !replayDragging))
                : (!world.isGameOver() || !world.particles().isEmpty()
                || !scorePopups.isEmpty() || !waterMergeEffects.isEmpty() || waterTornadoActive));
        if (running && !disposed && needsAnimation) postInvalidateOnAnimation();
    }

    private void updateGame(float dt) {
        if (dt <= 0f) return;
        if (!aiMode && runReplayRecordable && !world.isGameOver()) runElapsed += dt;
        updateThemeEffects(dt);
        world.setWarningLine(activeWarningLine());
        world.update(dt);

        consumeWorldEvents(dt, true);

        if (!readyToDrop && !world.isGameOver()) {
            nextReadyDelay -= dt;
            if (nextReadyDelay <= 0f) {
                if (selectedMode == ThemeData.GameMode.VISIBLE) {
                    currentLevel = nextLevel;
                    nextLevel = world.randomSpawnLevel();
                } else {
                    currentLevel = world.randomSpawnLevel();
                }
                heldX = clamp(heldX,
                        worldLeft + world.radiusFor(currentLevel),
                        worldRight - world.radiusFor(currentLevel));
                readyToDrop = true;
            }
        }

        updateAiController(dt);

        if (!aiMode && world.score() > currentBest) {
            currentBest = world.score();
            saveBest(currentBest);
        }

        if (!aiMode && !world.isGameOver()) {
            autosaveCountdown -= dt;
            if (autosaveCountdown <= 0f) {
                saveActiveGame();
                saveCurrentBestReplay();
                autosaveCountdown = 3.0f;
            }
        }

        if (world.isGameOver() && !bestSaved) {
            bestSaved = true;
            if (!aiMode) {
                saveBest(Math.max(currentBest, world.score()));
                saveCurrentBestReplay();
                clearActiveSave(selectedTheme, selectedMode);
            }
            playGameOverFeedback();
        }
    }

    private void consumeWorldEvents(float dt, boolean feedback) {
        for (GameWorld.ImpactEvent event : world.consumeImpactEvents()) {
            if (feedback) gameAudio.playImpact(event.strength, selectedTheme);
        }

        for (GameWorld.DivisionEvent event : world.consumeDivisionEvents()) {
            if (feedback) {
                scorePopups.add(new ScorePopup(event.x, event.y - dp(12f),
                        "分裂出" + ThemeData.name(selectedTheme, event.level),
                        1.05f, true));
                gameAudio.playDivision();
                if (!aiMode && !replayMode) vibrate(9);
            }
            if (!replayMode) autosaveCountdown = Math.min(autosaveCountdown, 0.35f);
        }

        List<GameWorld.MergeEvent> events = world.consumeMergeEvents();
        if (!events.isEmpty()) {
            int lastMergeLevel = -1;
            for (GameWorld.MergeEvent event : events) {
                if (feedback) {
                    if (event.comboCount >= 3) {
                        scorePopups.add(new ScorePopup(event.x, event.y,
                                event.comboCount + "连击 +" + event.gainedScore,
                                1.00f, false));
                    } else {
                        scorePopups.add(new ScorePopup(event.x, event.y, event.gainedScore));
                    }
                    if (selectedTheme == ThemeData.ThemeKind.WATER
                            && shouldShowWaterMergeEffect(event.newLevel)) {
                        addWaterMergeEffect(event.x, event.y, event.newLevel);
                    }
                    if (event.newLevel > ThemeData.MAX_SPAWN_LEVEL) {
                        scorePopups.add(new ScorePopup(event.x, event.y - dp(22f),
                                "合成" + ThemeData.name(selectedTheme, event.newLevel),
                                1.25f, true));
                    }
                }
                if (selectedTheme == ThemeData.ThemeKind.FOOD
                        && candyBlessingEnabled
                        && event.newLevel == ThemeData.LEVEL_COUNT - 1) {
                    candyBlessingCount = Math.min(999, candyBlessingCount + 1);
                    if (feedback) {
                        scorePopups.add(new ScorePopup(event.x, event.y - dp(46f),
                                "获得糖果祝福 ×" + candyBlessingCount,
                                1.65f, true));
                        gameAudio.playBlessingAward();
                    }
                    if (!replayMode) autosaveCountdown = Math.min(autosaveCountdown, 0.20f);
                }
                if (event.newLevel >= 0) lastMergeLevel = event.newLevel;
            }
            if (feedback && lastMergeLevel >= 0) playMergeFeedback(lastMergeLevel);
        }

        for (int i = waterMergeEffects.size() - 1; i >= 0; i--) {
            WaterMergeEffect effect = waterMergeEffects.get(i);
            effect.life -= dt;
            if (effect.life <= 0f) waterMergeEffects.remove(i);
        }
        for (int i = scorePopups.size() - 1; i >= 0; i--) {
            ScorePopup popup = scorePopups.get(i);
            popup.life -= dt;
            popup.y -= dp(popup.announcement ? 18f : 28f) * dt;
            if (popup.life <= 0f) scorePopups.remove(i);
        }
        if (!feedback) {
            scorePopups.clear();
            waterMergeEffects.clear();
            world.consumeImpactEvents();
        }
    }

    private void startNewGame() {
        stopReplayAndRestoreSettings();
        cancelAiPlanning();
        aiMode = false;
        setKeepScreenOn(false);
        clearActiveSave(selectedTheme, selectedMode);
        runSeed = System.nanoTime() ^ ((long) selectedTheme.ordinal() << 35)
                ^ ((long) selectedMode.ordinal() << 27);
        random.setSeed(runSeed ^ 0x3C6EF372FE94F82BL);
        world.setTheme(selectedTheme);
        world.setBacteriaDivisionEnabled(bacteriaDivisionEnabled);
        calculateWorldBounds();
        world.setRunSeed(runSeed);
        world.reset();
        world.setWarningLine(warningLine);
        scorePopups.clear();
        waterMergeEffects.clear();
        clearJellyOrientationState();
        screenState = ScreenState.GAME;
        restartConfirmVisible = false;
        currentLevel = world.randomSpawnLevel();
        nextLevel = world.randomSpawnLevel();
        readyToDrop = true;
        bestSaved = false;
        aiming = false;
        candyBlessingArmed = false;
        candyBlessingCount = 0;
        nextReadyDelay = 0f;
        liveAccumulator = 0f;
        visualClock = 0f;
        tideClock = 0f;
        wormholeCountdown = 28f + random.nextFloat() * 12f;
        resetWaterTornado(50f + random.nextFloat() * 30f);
        fishCountdown = 15f + random.nextFloat() * 18f;
        autosaveCountdown = 3.0f;
        ambientFish = null;
        heldX = screenW * 0.5f;
        currentBest = loadBest(selectedTheme, selectedMode);
        beginRunRecording(runSeed);
        lastFrameNanos = System.nanoTime();
        saveActiveGame();
        invalidate();
    }

    private void startAiGame() {
        // AI演示使用当前菜单选择的主题与模式，但不清除、覆盖或续写玩家自己的存档。
        stopReplayAndRestoreSettings();
        cancelAiPlanning();
        aiMode = true;
        setKeepScreenOn(true);
        long aiSeed = System.nanoTime() ^ 0xA54FF53A5F1D36F1L;
        random.setSeed(aiSeed ^ 0x510E527FADE682D1L);
        world.setTheme(selectedTheme);
        world.setBacteriaDivisionEnabled(bacteriaDivisionEnabled);
        calculateWorldBounds();
        world.setRunSeed(aiSeed);
        world.reset();
        world.setWarningLine(warningLine);
        scorePopups.clear();
        waterMergeEffects.clear();
        clearJellyOrientationState();
        screenState = ScreenState.GAME;
        restartConfirmVisible = false;
        currentLevel = world.randomSpawnLevel();
        nextLevel = world.randomSpawnLevel();
        readyToDrop = true;
        bestSaved = false;
        aiming = false;
        candyBlessingArmed = false;
        candyBlessingCount = 0;
        nextReadyDelay = 0f;
        liveAccumulator = 0f;
        visualClock = 0f;
        tideClock = 0f;
        wormholeCountdown = 28f + random.nextFloat() * 12f;
        resetWaterTornado(50f + random.nextFloat() * 30f);
        fishCountdown = 15f + random.nextFloat() * 18f;
        autosaveCountdown = 3f;
        ambientFish = null;
        heldX = screenW * 0.5f;
        currentBest = loadBest(selectedTheme, selectedMode);
        resetAiMotion();
        lastFrameNanos = System.nanoTime();
        invalidate();
    }

    private void resetAiMotion() {
        cancelAiPlanning();
        aiMotionPhase = 0;
        aiMotionTimer = 0f;
        aiMoveDuration = 0.34f * AI_PACE_SCALE;
        aiStartX = heldX;
        aiTargetX = heldX;
        aiming = false;
    }

    private void updateAiController(float dt) {
        if (!aiMode || world.isGameOver() || !readyToDrop) {
            if (aiPlanFuture != null) cancelAiPlanning();
            return;
        }
        aiMotionTimer += dt;
        if (aiMotionPhase == 0) {
            if (aiMotionTimer < 0.10f * AI_PACE_SCALE) return;
            if (aiPlanFuture == null) {
                requestAiPlan();
                return;
            }
            if (!aiPlanFuture.isDone()) return;
            try {
                aiTargetX = aiPlanFuture.get();
            } catch (Exception exception) {
                aiTargetX = (worldLeft + worldRight) * 0.5f;
            } finally {
                aiPlanFuture = null;
            }
            aiStartX = heldX;
            float distanceRatio = Math.abs(aiTargetX - aiStartX)
                    / Math.max(1f, worldRight - worldLeft);
            if (distanceRatio < 0.018f) {
                heldX = aiTargetX;
                dropCurrent();
                resetAiMotion();
                return;
            }
            aiMoveDuration = (0.19f + distanceRatio * 0.20f) * AI_PACE_SCALE;
            aiMotionTimer = 0f;
            aiMotionPhase = 1;
            aiming = true;
            return;
        }
        if (aiMotionPhase == 1) {
            float t = clamp(aiMotionTimer / Math.max(0.01f, aiMoveDuration), 0f, 1f);
            float eased = t * t * (3f - 2f * t);
            heldX = aiStartX + (aiTargetX - aiStartX) * eased;
            if (t >= 1f) {
                heldX = aiTargetX;
                dropCurrent();
                resetAiMotion();
            }
        }
    }

    private void requestAiPlan() {
        if (disposed || aiExecutor.isShutdown()) return;
        final GameWorld planner = world.snapshotForAi();
        final int capturedLevel = currentLevel;
        final int capturedNext = nextLevel;
        final boolean nextKnown = selectedMode == ThemeData.GameMode.VISIBLE;
        final int generation = ++aiPlanGeneration;
        final float center = (worldLeft + worldRight) * 0.5f;
        aiPlanFuture = aiExecutor.submit(() -> {
            float result = planner.chooseAiDropX(capturedLevel, capturedNext, nextKnown);
            return generation == aiPlanGeneration ? result : center;
        });
    }

    private void cancelAiPlanning() {
        aiPlanGeneration++;
        if (aiPlanFuture != null) {
            aiPlanFuture.cancel(true);
            aiPlanFuture = null;
        }
    }

    private void continueOrStartGame() {
        aiMode = false;
        setKeepScreenOn(false);
        if (!restoreActiveGame()) startNewGame();
    }

    private void dropCurrent() {
        if (replayMode || !readyToDrop || world.isGameOver()) return;
        float radius = world.radiusFor(currentLevel);
        heldX = clamp(heldX, worldLeft + radius, worldRight - radius);
        recordRunEvent(REPLAY_EVENT_DROP, currentLevel, heldX, world.spawnYFor(currentLevel));
        world.drop(currentLevel, heldX);
        readyToDrop = false;
        nextReadyDelay = aiMode ? 0.20f * AI_PACE_SCALE : 0.34f;
        aiming = false;
        gameAudio.playDrop(selectedTheme);
        autosaveCountdown = Math.min(autosaveCountdown, 0.40f);
        if (!aiMode) vibrate(10);
    }

    private void beginRunRecording(long seed) {
        runSeed = seed;
        runElapsed = 0f;
        runReplayVersion = 3;
        runInitialEffectFlags = effectFlags();
        liveAccumulator = 0f;
        encodedEventCount = -1;
        runReplayEvents.clear();
        runReplayRecordable = true;
    }

    private void recordRunEvent(int type, int level, float worldX, float worldY) {
        if (aiMode || replayMode || !runReplayRecordable) return;
        float nx = clamp((worldX - worldLeft) / Math.max(1f, worldRight - worldLeft), 0f, 1f);
        float ny = clamp((worldY - worldTop) / Math.max(1f, worldBottom - worldTop), 0f, 1f);
        ReplayEvent event = new ReplayEvent(runElapsed, type, level, nx, ny);
        event.rawX = worldX;
        event.rawY = worldY;
        event.recordedLeft = worldLeft;
        event.recordedTop = worldTop;
        event.recordedWidth = worldRight - worldLeft;
        event.recordedHeight = worldBottom - worldTop;
        runReplayEvents.add(event);
    }

    private String encodeRunEvents() {
        if (encodedEventCount == runReplayEvents.size()) return encodedEventCache;
        try {
            JSONArray array = new JSONArray();
            for (ReplayEvent event : runReplayEvents) array.put(event.toJson());
            encodedEventCache = array.toString();
            encodedEventCount = runReplayEvents.size();
            return encodedEventCache;
        } catch (JSONException exception) {
            return "[]";
        }
    }

    private void decodeRunEvents(String encoded) {
        encodedEventCount = -1;
        runReplayEvents.clear();
        if (encoded == null || encoded.isEmpty()) return;
        try {
            JSONArray array = new JSONArray(encoded);
            for (int i = 0; i < array.length(); i++) {
                ReplayEvent event = ReplayEvent.fromJson(array.optJSONObject(i));
                if (event != null) runReplayEvents.add(event);
            }
        } catch (JSONException ignored) {
            runReplayEvents.clear();
        }
    }

    private void saveCurrentBestReplay() {
        // 菜单已经可以切换主题；此时 world 仍是上一局，不能写入新主题的回放键。
        if (screenState != ScreenState.GAME || aiMode || replayMode
                || !runReplayRecordable || runReplayEvents.isEmpty()) return;
        int score = world.score();
        if (score <= 0 || score < loadBest(selectedTheme, selectedMode)) return;
        ReplayRecord record = new ReplayRecord();
        record.version = runReplayVersion;
        record.seed = runSeed;
        record.duration = Math.max(runElapsed, 0.10f);
        record.score = score;
        record.tide = (runInitialEffectFlags & 1) != 0;
        record.wormhole = (runInitialEffectFlags & 2) != 0;
        record.candy = (runInitialEffectFlags & 4) != 0;
        record.bacteria = (runInitialEffectFlags & 8) != 0;
        record.tornado = (runInitialEffectFlags & 16) != 0;
        record.events.addAll(runReplayEvents);
        String encoded = record.encode();
        if (encoded != null) preferences.edit()
                .putString(replayKey(selectedTheme, selectedMode), encoded).apply();
    }

    private ReplayRecord loadReplayRecord(ThemeData.ThemeKind theme, ThemeData.GameMode mode) {
        String encoded = preferences.getString(replayKey(theme, mode), "");
        if (!encoded.equals(cachedReplayJson)) {
            cachedReplayJson = encoded;
            cachedReplayRecord = ReplayRecord.decode(encoded);
        }
        if (cachedReplayRecord == null || cachedReplayRecord.score != loadBest(theme, mode)) return null;
        return cachedReplayRecord;
    }

    private static String replayKey(ThemeData.ThemeKind theme, ThemeData.GameMode mode) {
        return "replay_" + theme.name() + "_" + mode.name();
    }

    private boolean startHighestScoreReplay() {
        ReplayRecord record = loadReplayRecord(selectedTheme, selectedMode);
        if (record == null) return false;
        cancelAiPlanning();
        aiMode = false;
        setKeepScreenOn(false);
        saveReplaySettings();
        replayRecord = record;
        tideEnabled = record.tide;
        wormholeEnabled = record.wormhole;
        candyBlessingEnabled = record.candy;
        bacteriaDivisionEnabled = record.bacteria;
        waterTornadoEnabled = record.tornado;
        replayMode = true;
        replayPaused = false;
        replayDragging = false;
        replaySeeking = false;
        resetReplaySimulation();
        screenState = ScreenState.GAME;
        restartConfirmVisible = false;
        currentBest = record.score;
        lastFrameNanos = System.nanoTime();
        invalidate();
        return true;
    }

    private void saveReplaySettings() {
        if (replaySettingsSaved) return;
        savedTideEnabled = tideEnabled;
        savedWormholeEnabled = wormholeEnabled;
        savedCandyBlessingEnabled = candyBlessingEnabled;
        savedBacteriaDivisionEnabled = bacteriaDivisionEnabled;
        savedWaterTornadoEnabled = waterTornadoEnabled;
        replaySettingsSaved = true;
    }

    private void stopReplayAndRestoreSettings() {
        replayMode = false;
        replayPaused = false;
        replayDragging = false;
        replaySeeking = false;
        replayRecord = null;
        if (replaySettingsSaved) {
            tideEnabled = savedTideEnabled;
            wormholeEnabled = savedWormholeEnabled;
            candyBlessingEnabled = savedCandyBlessingEnabled;
            bacteriaDivisionEnabled = savedBacteriaDivisionEnabled;
            waterTornadoEnabled = savedWaterTornadoEnabled;
            world.setBacteriaDivisionEnabled(bacteriaDivisionEnabled);
            replaySettingsSaved = false;
        }
    }

    private void resetReplaySimulation() {
        if (replayRecord == null) return;
        random.setSeed(replayRecord.seed ^ 0x3C6EF372FE94F82BL);
        world.setTheme(selectedTheme);
        world.setBacteriaDivisionEnabled(replayRecord.bacteria);
        calculateWorldBounds();
        world.setRunSeed(replayRecord.seed);
        world.reset();
        world.setWarningLine(warningLine);
        scorePopups.clear();
        waterMergeEffects.clear();
        clearJellyOrientationState();
        currentLevel = 0;
        nextLevel = 0;
        readyToDrop = false;
        aiming = false;
        candyBlessingArmed = false;
        candyBlessingCount = 0;
        nextReadyDelay = 0f;
        visualClock = 0f;
        tideClock = 0f;
        wormholeCountdown = 28f + random.nextFloat() * 12f;
        resetWaterTornado(50f + random.nextFloat() * 30f);
        fishCountdown = 15f + random.nextFloat() * 18f;
        ambientFish = null;
        replayClock = 0f;
        replayAccumulator = 0f;
        replayEventIndex = 0;
    }

    private float replayStep() {
        return replayRecord != null && replayRecord.version >= 2 ? SIMULATION_STEP : REPLAY_STEP;
    }

    private void updateReplay(float dt) {
        if (replayRecord == null || dt <= 0f || replayDragging) return;
        float step = replayStep();
        if (replaySeeking) {
            long deadline = System.nanoTime() + REPLAY_SEEK_BUDGET_NANOS;
            int steps = 0;
            while (replayClock + 0.0001f < replaySeekTarget && !world.isGameOver()
                    && steps < REPLAY_SEEK_STEPS_PER_FRAME) {
                advanceReplayStep(step, false);
                if (++steps > 0 && System.nanoTime() >= deadline) break;
            }
            if (replayClock + 0.0001f >= replaySeekTarget || world.isGameOver()) {
                replaySeeking = false;
                replayPaused = replayPausedBeforeSeek || world.isGameOver()
                        || replayClock >= replayRecord.duration - 0.0001f;
                scorePopups.clear();
                waterMergeEffects.clear();
            }
            return;
        }
        if (replayPaused) return;
        replayAccumulator += Math.min(dt, 0.05f);
        int steps = 0;
        while (replayAccumulator + 0.0000001f >= step && steps < 6
                && replayClock < replayRecord.duration - 0.0001f && !world.isGameOver()) {
            advanceReplayStep(step, true);
            replayAccumulator = Math.max(0f, replayAccumulator - step);
            steps++;
        }
        if (replayClock >= replayRecord.duration - 0.0001f || world.isGameOver()) {
            replayClock = Math.min(replayClock, replayRecord.duration);
            replayPaused = true;
            replayAccumulator = 0f;
        }
    }

    private void advanceReplayStep(float dt, boolean feedback) {
        if (replayRecord == null || dt <= 0f) return;
        float nextClock = Math.min(replayRecord.duration, replayClock + dt);
        float eventClock = replayRecord.version >= 2 ? replayClock : nextClock;
        while (replayEventIndex < replayRecord.events.size()
                && replayRecord.events.get(replayEventIndex).time <= eventClock + 0.0001f) {
            ReplayEvent event = replayRecord.events.get(replayEventIndex++);
            float x = worldLeft + clamp(event.x, 0f, 1f) * (worldRight - worldLeft);
            float y = worldTop + clamp(event.y, 0f, 1f) * (worldBottom - worldTop);
            if (!Float.isNaN(event.rawX) && event.recordedLeft == worldLeft
                    && event.recordedTop == worldTop && event.recordedWidth == worldRight - worldLeft
                    && event.recordedHeight == worldBottom - worldTop) {
                x = event.rawX;
                y = event.rawY;
            }
            if (event.type == REPLAY_EVENT_SETTINGS) {
                applyEffectFlags(event.level);
            } else if (event.type == REPLAY_EVENT_REMOVE) {
                if (world.removeBodyAt(x, y) >= 0) {
                    candyBlessingCount = Math.max(0, candyBlessingCount - 1);
                }
            } else {
                world.drop(event.level, x);
                if (feedback) gameAudio.playDrop(selectedTheme);
            }
        }
        replayClock = nextClock;
        updateThemeEffects(dt);
        world.setWarningLine(activeWarningLine());
        world.update(dt);
        consumeWorldEvents(dt, feedback);
    }

    private void requestReplaySeek(float target) {
        if (replayRecord == null) return;
        if (!replaySeeking) replayPausedBeforeSeek = replayPaused;
        replaySeekTarget = clamp(target, 0f, replayRecord.duration);
        resetReplaySimulation();
        replaySeeking = replaySeekTarget > 0.0001f;
        replayPaused = !replaySeeking && replayPausedBeforeSeek;
        if (!replaySeeking) replayClock = 0f;
        invalidate();
    }

    private void drawMenu(Canvas canvas) {
        drawBackground(canvas, selectedTheme, true);

        float screenHeightDp = screenH / Math.max(1f, density);
        boolean extraCompact = screenHeightDp < 590f;
        boolean compactLayout = screenHeightDp < 720f;
        float top = dp(extraCompact ? 10f : (compactLayout ? 24f : 34f));
        paint.setShader(null);
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(extraCompact ? 29f : (compactLayout ? 32f : 34f)));
        paint.setColor(textPrimary());
        canvas.drawText("万象合成", screenW * 0.5f, top + dp(30f), paint);
        aiTitleRect.set(screenW * 0.18f, top - dp(8f),
                screenW * 0.82f, top + dp(43f));
        drawMenuReplayButton(canvas, top);

        paint.setTypeface(FONT_NORMAL);
        paint.setTextSize(dp(extraCompact ? 12f : 13.5f));
        paint.setColor(textSecondary());
        canvas.drawText(aiSelectionMode
                        ? "AI助阵已唤出：选择主题和模式后开始观赏"
                        : "碰撞、合成，再创造一个完整世界",
                screenW * 0.5f, top + dp(55f), paint);

        float sectionY = top + dp(extraCompact ? 68f : (compactLayout ? 78f : 82f));
        drawSectionLabel(canvas, "选择主题", sectionY);
        float layoutScale = extraCompact
                ? clamp(screenHeightDp / 900f, 0.58f, 0.70f)
                : compactLayout
                ? clamp(screenHeightDp / 840f, 0.70f, 0.84f)
                : clamp(screenHeightDp / 760f, 0.82f, 1f);
        float cardGap = dp(extraCompact ? 5f : (compactLayout ? 6f : 7f));
        float cardW = (screenW - dp(28f) - cardGap * 2f) / 3f;
        float cardH = dp(96f) * layoutScale;
        float cardTop = sectionY + dp(extraCompact ? 8f : (compactLayout ? 12f : 14f));
        int columns = 3;
        int rowCount = (themeRects.length + columns - 1) / columns;
        for (int i = 0; i < themeRects.length; i++) {
            int row = i / columns;
            int column = i % columns;
            int itemsInRow = Math.min(columns, themeRects.length - row * columns);
            float rowWidth = itemsInRow * cardW + (itemsInRow - 1) * cardGap;
            float rowLeft = (screenW - rowWidth) * 0.5f;
            float l = rowLeft + column * (cardW + cardGap);
            float t = cardTop + row * (cardH + cardGap);
            themeRects[i].set(l, t, l + cardW, t + cardH);
            drawThemeCard(canvas, THEMES[i], themeRects[i],
                    selectedTheme.ordinal() == i);
        }

        float cardsBottom = cardTop + rowCount * cardH + (rowCount - 1) * cardGap;
        float modeLabelY = cardsBottom
                + dp(extraCompact ? 15f : (compactLayout ? 18f : 21f));
        drawSectionLabel(canvas, "选择模式", modeLabelY);
        float modeTop = modeLabelY
                + dp(extraCompact ? 8f : (compactLayout ? 11f : 14f));
        float modeGap = dp(10f);
        float modeW = (screenW - dp(28f) - modeGap) / 2f;
        float modeH = dp(extraCompact ? 72f : (compactLayout ? 78f : 82f))
                * layoutScale;
        for (int i = 0; i < modeRects.length; i++) {
            float l = dp(14f) + i * (modeW + modeGap);
            modeRects[i].set(l, modeTop, l + modeW, modeTop + modeH);
            drawModeCard(canvas, MODES[i], modeRects[i],
                    selectedMode.ordinal() == i);
        }

        float scoreTop = modeTop + modeH
                + dp(extraCompact ? 6f : (compactLayout ? 8f : 12f));
        float scoreHeight = dp(extraCompact ? 46f : (compactLayout ? 50f : 58f));
        tempRect.set(dp(14f), scoreTop, screenW - dp(14f), scoreTop + scoreHeight);
        drawGlassPanel(canvas, tempRect, 0.82f, dp(18f));
        paint.setTextAlign(Paint.Align.LEFT);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(12f));
        paint.setColor(textSecondary());
        canvas.drawText(selectedTheme.title + "主题最高分", tempRect.left + dp(16f), tempRect.top + dp(22f), paint);
        drawBestColumn(canvas, "随机", loadBest(selectedTheme, ThemeData.GameMode.RANDOM),
                tempRect.left + tempRect.width() * 0.53f, tempRect.centerY() + dp(7f));
        drawBestColumn(canvas, "可视", loadBest(selectedTheme, ThemeData.GameMode.VISIBLE),
                tempRect.left + tempRect.width() * 0.79f, tempRect.centerY() + dp(7f));

        float effectTop = tempRect.bottom
                + dp(extraCompact ? 6f : (compactLayout ? 8f : 12f));
        float effectHeight = dp(extraCompact ? 48f : (compactLayout ? 50f : 56f));
        effectRect.set(dp(14f), effectTop, screenW - dp(14f), effectTop + effectHeight);
        drawSpecialEffectSetting(canvas, effectRect);

        float audioTop = effectRect.bottom
                + dp(extraCompact ? 6f : (compactLayout ? 7f : 10f));
        float audioHeight = dp(extraCompact ? 38f : (compactLayout ? 40f : 44f));
        audioRect.set(dp(14f), audioTop, screenW - dp(14f), audioTop + audioHeight);
        drawAudioSetting(canvas, audioRect);

        float startTop = audioRect.bottom
                + dp(extraCompact ? 8f : (compactLayout ? 10f : 14f));
        float startHeight = dp(extraCompact ? 48f : (compactLayout ? 52f : 56f));
        startRect.set(dp(25f), startTop, screenW - dp(25f), startTop + startHeight);
        drawStartButton(canvas, startRect);

        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_NORMAL);
        paint.setTextSize(dp(11.5f));
        paint.setColor(textSecondary());
        float instructionY = startRect.bottom + dp(31f);
        if (instructionY <= screenH - dp(12f)) {
            canvas.drawText("拖动定位，松手投放；相同物体相撞后升级",
                    screenW * 0.5f, instructionY, paint);
        }
    }

    private void drawMenuReplayButton(Canvas canvas, float top) {
        float size = dp(39f);
        menuReplayRect.set(screenW - dp(12f) - size, top - dp(1f),
                screenW - dp(12f), top - dp(1f) + size);
        ReplayRecord record = loadReplayRecord(selectedTheme, selectedMode);
        boolean available = record != null;
        drawGlassPanel(canvas, menuReplayRect, available ? 0.86f : 0.48f, size * 0.5f);
        float cx = menuReplayRect.centerX() + dp(1.5f);
        float cy = menuReplayRect.centerY();
        path.reset();
        path.moveTo(cx - dp(5f), cy - dp(8f));
        path.lineTo(cx + dp(8f), cy);
        path.lineTo(cx - dp(5f), cy + dp(8f));
        path.close();
        paint.setShader(null);
        paint.setColor(withAlpha(available ? accentColor() : textSecondary(),
                available ? 235 : 90));
        canvas.drawPath(path, paint);
    }

    private void drawReplayControls(Canvas canvas) {
        if (replayRecord == null) return;
        float panelBottom = worldBottom - dp(12f);
        float panelTop = panelBottom - dp(48f);
        tempRect.set(worldLeft + dp(10f), panelTop, worldRight - dp(10f), panelBottom);
        drawGlassPanel(canvas, tempRect, 0.88f, dp(17f));

        replayPauseRect.set(tempRect.left + dp(7f), tempRect.top + dp(7f),
                tempRect.left + dp(41f), tempRect.bottom - dp(7f));
        paint.setShader(null);
        paint.setColor(withAlpha(accentColor(), 225));
        if (replayPaused && !replaySeeking) {
            path.reset();
            path.moveTo(replayPauseRect.centerX() - dp(4f), replayPauseRect.centerY() - dp(7f));
            path.lineTo(replayPauseRect.centerX() + dp(7f), replayPauseRect.centerY());
            path.lineTo(replayPauseRect.centerX() - dp(4f), replayPauseRect.centerY() + dp(7f));
            path.close();
            canvas.drawPath(path, paint);
        } else {
            canvas.drawRoundRect(replayPauseRect.centerX() - dp(6f),
                    replayPauseRect.centerY() - dp(7f), replayPauseRect.centerX() - dp(2f),
                    replayPauseRect.centerY() + dp(7f), dp(1.5f), dp(1.5f), paint);
            canvas.drawRoundRect(replayPauseRect.centerX() + dp(2f),
                    replayPauseRect.centerY() - dp(7f), replayPauseRect.centerX() + dp(6f),
                    replayPauseRect.centerY() + dp(7f), dp(1.5f), dp(1.5f), paint);
        }

        float barLeft = replayPauseRect.right + dp(8f);
        float barRight = tempRect.right - dp(53f);
        float barY = tempRect.centerY();
        replayProgressRect.set(barLeft, barY - dp(13f), barRight, barY + dp(13f));
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeWidth(dp(3f));
        stroke.setColor(withAlpha(textSecondary(), 85));
        canvas.drawLine(barLeft, barY, barRight, barY, stroke);
        float shownClock = replayDragging ? replayDragTarget : replayClock;
        float ratio = clamp(shownClock / Math.max(0.01f, replayRecord.duration), 0f, 1f);
        float thumbX = barLeft + (barRight - barLeft) * ratio;
        stroke.setColor(withAlpha(accentColor(), 230));
        canvas.drawLine(barLeft, barY, thumbX, barY, stroke);
        paint.setColor(accentColor());
        canvas.drawCircle(thumbX, barY, dp(5.2f), paint);

        paint.setTextAlign(Paint.Align.RIGHT);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(9f));
        paint.setColor(textPrimary());
        canvas.drawText(formatReplayTime(shownClock) + "/"
                        + formatReplayTime(replayRecord.duration),
                tempRect.right - dp(8f), barY + dp(3.5f), paint);
        if (replaySeeking) {
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setTextSize(dp(8.5f));
            paint.setColor(textSecondary());
            canvas.drawText("正在定位…", tempRect.centerX(), tempRect.top - dp(5f), paint);
        }
    }

    private static String formatReplayTime(float seconds) {
        int total = Math.max(0, Math.round(seconds));
        return (total / 60) + ":" + (total % 60 < 10 ? "0" : "") + (total % 60);
    }

    private void drawSpecialEffectSetting(Canvas canvas, RectF rect) {
        drawGlassPanel(canvas, rect, 0.82f, dp(17f));
        String title;
        String subtitle;
        boolean enabled;
        boolean switchable = selectedTheme != ThemeData.ThemeKind.FRUIT;
        if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) {
            title = "涨潮与退潮";
            subtitle = "完整涨退潮约 60 秒，警戒浪线上下缓慢浮动";
            enabled = tideEnabled;
        } else if (selectedTheme == ThemeData.ThemeKind.PLANET) {
            title = "虫洞漩涡";
            subtitle = "较低频率出现，并短暂吸收一枚可投放球体";
            enabled = wormholeEnabled;
        } else if (selectedTheme == ThemeData.ThemeKind.FOOD) {
            title = "糖果祝福";
            subtitle = "合成披萨获得，可点选消除一个美食";
            enabled = candyBlessingEnabled;
        } else if (selectedTheme == ThemeData.ThemeKind.BACTERIA) {
            title = "缓慢分裂";
            subtitle = "可投放等级会在有空间时产生更小细菌";
            enabled = bacteriaDivisionEnabled;
        } else if (selectedTheme == ThemeData.ThemeKind.WATER) {
            title = "水龙卷";
            subtitle = "低概率出现，卷起大部分水滴后重新落下";
            enabled = waterTornadoEnabled;
        } else {
            title = "经典果园";
            subtitle = "保持纯粹的水果合成规则";
            enabled = true;
        }

        paint.setShader(null);
        paint.setTextAlign(Paint.Align.LEFT);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(13f));
        paint.setColor(textPrimary());
        canvas.drawText(title, rect.left + dp(16f), rect.top + dp(23f), paint);
        paint.setTypeface(FONT_NORMAL);
        paint.setTextSize(dp(9.5f));
        paint.setColor(textSecondary());
        canvas.drawText(subtitle, rect.left + dp(16f), rect.top + dp(42f), paint);

        if (!switchable) {
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setTypeface(FONT_BOLD);
            paint.setTextSize(dp(10f));
            paint.setColor(accentColor());
            canvas.drawText("经典",
                    rect.right - dp(32f), rect.centerY() + dp(4f), paint);
            return;
        }

        float switchW = dp(43f);
        float switchH = dp(24f);
        float left = rect.right - dp(16f) - switchW;
        float top = rect.centerY() - switchH * 0.5f;
        tempRect.set(left, top, left + switchW, top + switchH);
        paint.setColor(enabled ? withAlpha(accentColor(), 225)
                : withAlpha(textSecondary(), 62));
        canvas.drawRoundRect(tempRect, switchH * 0.5f, switchH * 0.5f, paint);
        paint.setColor(enabled ? Color.WHITE : withAlpha(textSecondary(), 190));
        float knobX = enabled ? tempRect.right - switchH * 0.5f
                : tempRect.left + switchH * 0.5f;
        canvas.drawCircle(knobX, tempRect.centerY(), dp(8.5f), paint);
    }

    private void drawAudioSetting(Canvas canvas, RectF rect) {
        drawGlassPanel(canvas, rect, 0.82f, dp(16f));
        paint.setShader(null);
        paint.setTextAlign(Paint.Align.LEFT);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(12.5f));
        paint.setColor(textPrimary());
        canvas.drawText("音效", rect.left + dp(15f), rect.centerY() + dp(4.5f), paint);

        float gap = dp(6f);
        float chipHeight = Math.min(dp(27f), rect.height() - dp(8f));
        float chipWidth = Math.min(dp(92f), (rect.width() - dp(78f) - gap) * 0.5f);
        float top = rect.centerY() - chipHeight * 0.5f;
        dropSoundRect.set(rect.right - dp(12f) - chipWidth, top,
                rect.right - dp(12f), top + chipHeight);
        mergeSoundRect.set(dropSoundRect.left - gap - chipWidth, top,
                dropSoundRect.left - gap, top + chipHeight);
        drawAudioChip(canvas, mergeSoundRect, "合成声", mergeSoundEnabled);
        drawAudioChip(canvas, dropSoundRect, "坠落声", dropSoundEnabled);
    }

    private void drawAudioChip(Canvas canvas, RectF rect, String label, boolean enabled) {
        paint.setShader(null);
        paint.setColor(enabled ? withAlpha(accentColor(), 225)
                : withAlpha(textSecondary(), usesLightPanels() ? 34 : 54));
        canvas.drawRoundRect(rect, rect.height() * 0.5f, rect.height() * 0.5f, paint);
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeWidth(dp(1f));
        stroke.setColor(enabled ? withAlpha(Color.WHITE, 92)
                : withAlpha(textSecondary(), 92));
        canvas.drawRoundRect(rect, rect.height() * 0.5f, rect.height() * 0.5f, stroke);
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(9.8f));
        paint.setColor(enabled ? Color.WHITE : textSecondary());
        canvas.drawText(label + (enabled ? " 开" : " 关"),
                rect.centerX(), rect.centerY() + dp(3.5f), paint);
    }

    private void drawThemeCard(Canvas canvas, ThemeData.ThemeKind theme, RectF rect, boolean selected) {
        drawGlassPanel(canvas, rect, selected ? 0.93f : 0.72f, dp(18f));
        if (selected) {
            stroke.setShader(null);
            stroke.setStrokeWidth(dp(2.1f));
            stroke.setColor(accentColor());
            canvas.drawRoundRect(rect, dp(18f), dp(18f), stroke);
        }
        float iconR = Math.min(rect.width() * 0.24f, rect.height() * 0.225f);
        // 星球主题入口直接展示辨识度最高的质感星环行星。
        orbRenderer.setAnimationTime(visualClock + theme.ordinal() * 0.73f);
        int previewLevel = theme == ThemeData.ThemeKind.PLANET ? 8
                : ((theme == ThemeData.ThemeKind.FOOD || theme == ThemeData.ThemeKind.WATER)
                ? 2 : 4);
        orbRenderer.draw(canvas, theme, previewLevel,
                rect.centerX(), rect.top + rect.height() * 0.31f, iconR, 0f, 255, true);
        paint.setShader(null);
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(14f));
        paint.setColor(textPrimary());
        canvas.drawText(theme.title, rect.centerX(), rect.top + rect.height() * 0.70f, paint);
        paint.setTypeface(FONT_NORMAL);
        paint.setTextSize(dp(9.5f));
        paint.setColor(textSecondary());
        canvas.drawText(theme.subtitle, rect.centerX(), rect.top + rect.height() * 0.88f, paint);
    }

    private void drawModeCard(Canvas canvas, ThemeData.GameMode mode, RectF rect, boolean selected) {
        drawGlassPanel(canvas, rect, selected ? 0.93f : 0.72f, dp(17f));
        if (selected) {
            stroke.setStrokeWidth(dp(2f));
            stroke.setColor(accentColor());
            stroke.setShader(null);
            canvas.drawRoundRect(rect, dp(17f), dp(17f), stroke);
        }
        float iconX = rect.left + dp(27f);
        float iconY = rect.centerY();
        float contentScale = clamp(rect.height() / dp(78f), 0.72f, 1f);
        paint.setStyle(Paint.Style.FILL);
        paint.setShader(null);
        paint.setColor(selected ? accentColor() : withAlpha(textSecondary(), 210));
        canvas.drawCircle(iconX, iconY, dp(13f) * contentScale, paint);
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(13f) * contentScale);
        paint.setColor(usesLightPanels() ? Color.rgb(38, 57, 65) : Color.WHITE);
        canvas.drawText(mode == ThemeData.GameMode.RANDOM ? "?" : "2", iconX, iconY + dp(4.5f), paint);

        paint.setTextAlign(Paint.Align.LEFT);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(13.5f) * contentScale);
        paint.setColor(textPrimary());
        canvas.drawText(mode.title, rect.left + dp(50f),
                rect.top + rect.height() * 0.39f, paint);
        paint.setTypeface(FONT_NORMAL);
        paint.setTextSize(dp(9.8f) * contentScale);
        paint.setColor(textSecondary());
        drawTwoLineText(canvas, mode.subtitle, rect.left + dp(50f),
                rect.top + rect.height() * 0.66f, rect.right - dp(10f),
                dp(12f) * contentScale);
    }

    private void drawBestColumn(Canvas canvas, String label, int score, float x, float y) {
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_NORMAL);
        paint.setTextSize(dp(10.5f));
        paint.setColor(textSecondary());
        canvas.drawText(label, x, y - dp(13f), paint);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(19f));
        paint.setColor(textPrimary());
        canvas.drawText(String.valueOf(score), x, y + dp(10f), paint);
    }

    private void drawStartButton(Canvas canvas, RectF rect) {
        // 开关控件会使用半透明颜色；开始按钮必须主动重置画笔，保持恒定亮度与不透明度。
        paint.setStyle(Paint.Style.FILL);
        paint.setShader(null);
        paint.setAlpha(255);
        paint.setColor(Color.WHITE);
        int c1;
        int c2;
        switch (selectedTheme) {
            case JELLYFISH:
                c1 = Color.rgb(84, 205, 231);
                c2 = Color.rgb(122, 87, 232);
                break;
            case PLANET:
                c1 = Color.rgb(98, 139, 255);
                c2 = Color.rgb(169, 91, 235);
                break;
            case FOOD:
                c1 = Color.rgb(255, 167, 74);
                c2 = Color.rgb(232, 78, 136);
                break;
            case BACTERIA:
                c1 = Color.rgb(43, 194, 161);
                c2 = Color.rgb(83, 104, 220);
                break;
            case WATER:
                c1 = Color.rgb(55, 199, 235);
                c2 = Color.rgb(55, 112, 224);
                break;
            case FRUIT:
            default:
                c1 = Color.rgb(239, 154, 58);
                c2 = Color.rgb(214, 79, 61);
                break;
        }
        paint.setShader(new LinearGradient(rect.left, rect.top, rect.right, rect.bottom,
                c1, c2, Shader.TileMode.CLAMP));
        canvas.drawRoundRect(rect, dp(20f), dp(20f), paint);
        paint.setShader(null);
        paint.setAlpha(255);
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(18f));
        paint.setColor(Color.WHITE);
        String label = aiSelectionMode ? "观看AI操作"
                : (hasActiveSave(selectedTheme, selectedMode) ? "继续游戏" : "开始游戏");
        canvas.drawText(label, rect.centerX(), rect.centerY() + dp(6f), paint);
        paint.setAlpha(255);
    }

    private void drawGame(Canvas canvas) {
        drawBackground(canvas, selectedTheme, false);
        drawAmbientFish(canvas);
        drawGameContainer(canvas);
        drawWaterTornado(canvas);
        drawWaterMergeEffects(canvas);
        drawWormhole(canvas);
        drawHud(canvas);
        drawWorldObjects(canvas);
        if (!replayMode) drawHeldObject(canvas);
        drawParticles(canvas);
        drawScorePopups(canvas);
        if (replayMode) drawReplayControls(canvas);
        else if (world.isGameOver()) drawGameOverOverlay(canvas);
        if (restartConfirmVisible) drawRestartConfirmation(canvas);
    }

    private static boolean shouldShowWaterMergeEffect(int level) {
        return level == 4 || level == 5 || level == 6 || level == 8 || level == 10;
    }

    private void addWaterMergeEffect(float x, float y, int level) {
        if (waterMergeEffects.size() >= 10) waterMergeEffects.remove(0);
        waterMergeEffects.add(new WaterMergeEffect(x, y, level));
    }

    private void drawWaterTornado(Canvas canvas) {
        if (selectedTheme != ThemeData.ThemeKind.WATER || !waterTornadoActive) return;
        float total = 4.65f;
        float fadeIn = clamp(waterTornadoAge / 0.72f, 0f, 1f);
        float fadeOut = clamp((total - waterTornadoAge) / 0.82f, 0f, 1f);
        float visibility = fadeIn * fadeOut;
        float cx = waterTornadoX
                + (float) Math.sin(waterTornadoAge * 2.35f) * dp(7f);
        float baseY = worldBottom - dp(10f);
        float topY = worldTop + (worldBottom - worldTop) * 0.16f;
        float height = Math.max(dp(80f), baseY - topY);
        // 水龙卷宽度必须由当前游戏区域实时计算。v28 直接引用了不存在的
        // worldWidth，导致 GitHub 构建出现 10 个 cannot find symbol。
        float worldWidth = Math.max(dp(1f), worldRight - worldLeft);

        canvas.save();
        canvas.clipRect(worldLeft + dp(2f), worldTop + dp(2f),
                worldRight - dp(2f), worldBottom - dp(2f));
        paint.setShader(new RadialGradient(cx, baseY - height * 0.48f,
                worldWidth * 0.38f,
                Color.argb((int) (74f * visibility), 189, 247, 255),
                Color.argb(0, 189, 247, 255), Shader.TileMode.CLAMP));
        canvas.drawCircle(cx, baseY - height * 0.48f, worldWidth * 0.38f, paint);
        paint.setShader(null);

        // 半透明漏斗底色放在旋转水带后面，视觉明显但不遮住水滴。
        path.reset();
        path.moveTo(cx - dp(7f), baseY);
        path.cubicTo(cx - worldWidth * 0.055f, baseY - height * 0.34f,
                cx - worldWidth * 0.20f, topY + height * 0.18f,
                cx - worldWidth * 0.22f, topY);
        path.lineTo(cx + worldWidth * 0.22f, topY);
        path.cubicTo(cx + worldWidth * 0.20f, topY + height * 0.18f,
                cx + worldWidth * 0.055f, baseY - height * 0.34f,
                cx + dp(7f), baseY);
        path.close();
        paint.setShader(new LinearGradient(cx, topY, cx, baseY,
                Color.argb((int) (38f * visibility), 224, 253, 255),
                Color.argb((int) (82f * visibility), 90, 211, 232),
                Shader.TileMode.CLAMP));
        canvas.drawPath(path, paint);
        paint.setShader(null);

        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        for (int arm = 0; arm < 5; arm++) {
            path.reset();
            for (int i = 0; i <= 28; i++) {
                float u = i / 28f;
                float radius = dp(4f) + worldWidth * (0.025f + u * 0.185f);
                double angle = waterTornadoDirection * (waterTornadoAge * 5.6f
                        + arm * Math.PI * 2.0 / 5.0 + u * Math.PI * 3.8);
                float x = cx + (float) Math.cos(angle) * radius;
                float y = baseY - u * height
                        + (float) Math.sin(angle * 0.55) * dp(2.8f);
                if (i == 0) path.moveTo(x, y); else path.lineTo(x, y);
            }
            stroke.setStrokeWidth(dp(1.2f + arm * 0.22f));
            stroke.setColor(Color.argb((int) ((92f + arm * 14f) * visibility),
                    arm % 2 == 0 ? 207 : 141,
                    arm % 2 == 0 ? 252 : 235,
                    255));
            canvas.drawPath(path, stroke);
        }

        for (int ring = 0; ring < 7; ring++) {
            float u = (ring + 0.55f) / 7.5f;
            float y = baseY - u * height;
            float radius = dp(7f) + worldWidth * (0.035f + u * 0.16f);
            tempRect.set(cx - radius, y - radius * 0.20f,
                    cx + radius, y + radius * 0.20f);
            stroke.setStrokeWidth(dp(0.9f + (ring % 3) * 0.25f));
            stroke.setColor(Color.argb((int) ((70f + ring * 9f) * visibility),
                    225, 253, 255));
            float start = waterTornadoAge * 160f * waterTornadoDirection + ring * 37f;
            canvas.drawArc(tempRect, start, 215f, false, stroke);
        }
        canvas.restore();
        paint.setShader(null);
        stroke.setShader(null);
        stroke.setPathEffect(null);
    }

    private void drawWaterMergeEffects(Canvas canvas) {
        if (selectedTheme != ThemeData.ThemeKind.WATER || waterMergeEffects.isEmpty()) return;
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        for (WaterMergeEffect effect : waterMergeEffects) {
            float progress = clamp(1f - effect.life / effect.maxLife, 0f, 1f);
            float fade = 1f - progress;
            fade *= fade;
            float base = dp(17f + effect.level * 1.75f);
            int color = ThemeData.primary(ThemeData.ThemeKind.WATER, effect.level);

            // 融合点先形成一层浅水面，再向外扩散为三圈椭圆涟漪。
            float flashW = base * (0.80f + progress * 1.55f);
            tempRect.set(effect.x - flashW, effect.y - flashW * 0.25f,
                    effect.x + flashW, effect.y + flashW * 0.25f);
            paint.setShader(null);
            paint.setColor(withAlpha(blend(color, Color.WHITE, 0.48f),
                    (int) (36f * fade)));
            canvas.drawOval(tempRect, paint);

            for (int ring = 0; ring < 3; ring++) {
                float local = progress * 1.24f - ring * 0.16f;
                if (local < 0f || local > 1f) continue;
                float radius = base * (0.50f + local * 2.65f);
                tempRect.set(effect.x - radius, effect.y - radius * 0.29f,
                        effect.x + radius, effect.y + radius * 0.29f);
                stroke.setStrokeWidth(Math.max(dp(0.75f),
                        dp(1.55f - ring * 0.22f) * (1f - local * 0.35f)));
                stroke.setColor(withAlpha(ring == 1
                                ? Color.rgb(255, 205, 237)
                                : blend(color, Color.WHITE, 0.62f),
                        (int) (155f * fade * (1f - local))));
                canvas.drawOval(tempRect, stroke);
            }

            // 前半段抛出少量水珠；轨迹由等级和序号确定，不在每帧调用随机数。
            float splashProgress = clamp(progress / 0.64f, 0f, 1f);
            if (splashProgress < 1f) {
                float lift = (float) Math.sin(splashProgress * Math.PI);
                for (int i = 0; i < 8; i++) {
                    float direction = (i - 3.5f) / 3.5f;
                    float travel = base * (0.55f + (i % 3) * 0.18f);
                    float x = effect.x + direction * travel * splashProgress;
                    float y = effect.y - base * (0.58f + (i % 4) * 0.16f) * lift
                            + base * 0.15f * splashProgress;
                    float size = dp(1.3f + (i % 3) * 0.45f)
                            * (1f - splashProgress * 0.30f);
                    paint.setColor(withAlpha(i % 3 == 0
                                    ? Color.rgb(255, 190, 231)
                                    : Color.rgb(185, 251, 249),
                            (int) (210f * fade)));
                    canvas.drawOval(x - size * 0.70f, y - size,
                            x + size * 0.70f, y + size, paint);
                }
            }
        }
    }

    private void drawGameContainer(Canvas canvas) {
        tempRect.set(worldLeft, worldTop, worldRight, worldBottom);
        // 独立画笔保证透明度恒定为 40%，不会再被粒子或文字状态污染。
        containerPaint.setStyle(Paint.Style.FILL);
        containerPaint.setShader(null);
        containerPaint.setColor(gameContainerColor());
        containerPaint.setAlpha(102);
        canvas.drawRoundRect(tempRect, dp(22f), dp(22f), containerPaint);

        stroke.setAlpha(255);
        stroke.setShader(null);
        stroke.setStrokeWidth(dp(1.5f));
        stroke.setColor(containerBorder());
        stroke.setPathEffect(null);
        canvas.drawRoundRect(tempRect, dp(22f), dp(22f), stroke);

        float danger = world.dangerRatio();
        stroke.setStrokeWidth(dp(1.4f) + dp(1.4f) * danger);
        stroke.setPathEffect(warningDash);
        int lineColor = blend(containerLine(), Color.rgb(255, 76, 76), danger);
        stroke.setColor(withAlpha(lineColor, (int) (150 + 105 * danger)));
        float activeLine = activeWarningLine();
        if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) {
            drawTideWarningLine(canvas, activeLine);
        } else {
            canvas.drawLine(worldLeft + dp(10f), activeLine,
                    worldRight - dp(10f), activeLine, stroke);
        }
        stroke.setPathEffect(null);

        paint.setShader(null);
        paint.setTextAlign(Paint.Align.LEFT);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(9f));
        paint.setColor(withAlpha(lineColor, (int) (145 + danger * 90)));
        String warningText = danger > 0.05f ? "危险：请尽快合成"
                : (selectedTheme == ThemeData.ThemeKind.JELLYFISH ? "潮汐警戒线" : "警戒线");
        canvas.drawText(warningText, worldLeft + dp(15f), activeLine - dp(8f), paint);
    }

    private float activeWarningLine() {
        if (selectedTheme != ThemeData.ThemeKind.JELLYFISH || !tideEnabled) {
            return warningLine;
        }
        float amplitude = (warningLine - worldTop) * 0.12f;
        float phase = tideClock * (float) (Math.PI * 2.0 / TIDE_CYCLE_SECONDS);
        return warningLine + (float) Math.sin(phase) * amplitude;
    }

    private void drawTideWarningLine(Canvas canvas, float lineY) {
        float left = worldLeft + dp(10f);
        float right = worldRight - dp(10f);
        float amplitude = dp(4.2f);
        float wavelength = dp(34f);
        float phase = tideClock * 0.95f;
        path.reset();
        int samples = Math.max(24, (int) ((right - left) / dp(4f)));
        for (int i = 0; i <= samples; i++) {
            float t = i / (float) samples;
            float x = left + (right - left) * t;
            float y = lineY + (float) Math.sin((x - left) / wavelength
                    * Math.PI * 2.0 + phase) * amplitude;
            if (i == 0) path.moveTo(x, y); else path.lineTo(x, y);
        }
        canvas.drawPath(path, stroke);

        // 少量浪花圆点强化水面感，位置确定，不使用逐帧随机数。
        paint.setShader(null);
        paint.setColor(withAlpha(stroke.getColor(), 108));
        for (int i = 0; i < 4; i++) {
            float x = left + (i + 0.7f) * (right - left) / 4.3f;
            float y = lineY + (float) Math.sin((x - left) / wavelength
                    * Math.PI * 2.0 + phase) * amplitude - dp(2.2f);
            canvas.drawCircle(x, y, dp(1.5f + (i % 2) * 0.5f), paint);
        }
    }

    private void updateThemeEffects(float dt) {
        visualClock = (visualClock + dt) % 1000f;
        if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) {
            if (tideEnabled) tideClock = (tideClock + dt) % (TIDE_CYCLE_SECONDS * 10f);
            updateAmbientFish(dt);
        } else {
            ambientFish = null;
        }

        if (selectedTheme == ThemeData.ThemeKind.PLANET && wormholeEnabled) {
            if (!world.isWormholeActive()) {
                wormholeCountdown -= dt;
                if (wormholeCountdown <= 0f) {
                    // 极低概率只跳过“这一次”触发；随后重新等待，整局仍会继续尝试出现虫洞。
                    if (random.nextFloat() < 0.03f) {
                        wormholeCountdown = 34f + random.nextFloat() * 22f;
                    } else if (world.startWormhole()) {
                        wormholeCountdown = 34f + random.nextFloat() * 22f;
                        if (!replaySeeking) vibrate(18);
                    } else {
                        wormholeCountdown = 7.0f;
                    }
                }
            }
        }

        if (selectedTheme == ThemeData.ThemeKind.WATER && waterTornadoEnabled) {
            updateWaterTornado(dt);
        } else {
            waterTornadoActive = false;
            waterTornadoAge = 0f;
            waterTornadoBurstCount = 0;
        }
    }

    private void resetWaterTornado(float countdown) {
        waterTornadoCountdown = Math.max(8f, countdown);
        waterTornadoActive = false;
        waterTornadoAge = 0f;
        waterTornadoBurstCount = 0;
        waterTornadoX = screenW * 0.5f;
        waterTornadoDirection = random.nextBoolean() ? 1 : -1;
    }

    private void updateWaterTornado(float dt) {
        if (world.isGameOver()) {
            waterTornadoActive = false;
            return;
        }
        if (!waterTornadoActive) {
            waterTornadoCountdown -= dt;
            if (waterTornadoCountdown > 0f) return;
            // 较长等待后只以低概率真正出现；未触发时过一段时间再检查。
            if (world.bodies().size() >= 4 && random.nextFloat() < 0.24f) {
                waterTornadoActive = true;
                waterTornadoAge = 0f;
                waterTornadoBurstCount = 0;
                waterTornadoX = worldLeft + (worldRight - worldLeft)
                        * (0.30f + random.nextFloat() * 0.40f);
                waterTornadoDirection = random.nextBoolean() ? 1 : -1;
            } else {
                waterTornadoCountdown = 22f + random.nextFloat() * 28f;
            }
            return;
        }

        waterTornadoAge += dt;
        while (waterTornadoBurstCount < WATER_TORNADO_BURST_TIMES.length
                && waterTornadoAge >= WATER_TORNADO_BURST_TIMES[waterTornadoBurstCount]) {
            int direction = (waterTornadoBurstCount & 1) == 0
                    ? waterTornadoDirection : -waterTornadoDirection;
            if (world.triggerWaterTornado(waterTornadoX, direction,
                    WATER_TORNADO_BURST_STRENGTHS[waterTornadoBurstCount])) {
                if (!aiMode && !replayMode) vibrate(13 + waterTornadoBurstCount * 3);
            }
            waterTornadoBurstCount++;
        }
        if (waterTornadoAge >= 4.65f) {
            waterTornadoActive = false;
            waterTornadoAge = 0f;
            waterTornadoBurstCount = 0;
            waterTornadoCountdown = 60f + random.nextFloat() * 50f;
        }
    }

    private void updateAmbientFish(float dt) {
        if (ambientFish != null) {
            ambientFish.life -= dt;
            ambientFish.phase += dt * 8.5f;
            ambientFish.x += ambientFish.direction * ambientFish.speed * dt;
            boolean outside = ambientFish.direction > 0
                    ? ambientFish.x > screenW + ambientFish.size * 4f
                    : ambientFish.x < -ambientFish.size * 4f;
            if (ambientFish.life <= 0f || outside) ambientFish = null;
            return;
        }

        fishCountdown -= dt;
        if (fishCountdown > 0f) return;
        AmbientFish fish = new AmbientFish();
        fish.direction = random.nextBoolean() ? 1 : -1;
        fish.size = dp(6.5f + random.nextFloat() * 3.0f);
        fish.x = fish.direction > 0 ? -fish.size * 3f : screenW + fish.size * 3f;
        fish.y = worldTop + (worldBottom - worldTop) * (0.22f + random.nextFloat() * 0.48f);
        fish.speed = screenW * (0.105f + random.nextFloat() * 0.035f);
        fish.phase = random.nextFloat() * (float) (Math.PI * 2.0);
        fish.maxLife = 12f;
        fish.life = fish.maxLife;
        fish.color = random.nextBoolean() ? Color.rgb(73, 205, 218) : Color.rgb(134, 145, 235);
        ambientFish = fish;
        fishCountdown = 24f + random.nextFloat() * 22f;
    }

    private void drawAmbientFish(Canvas canvas) {
        if (selectedTheme != ThemeData.ThemeKind.JELLYFISH || ambientFish == null) return;
        AmbientFish fish = ambientFish;
        float elapsed = fish.maxLife - fish.life;
        float fade = Math.min(1f, Math.min(elapsed / 0.7f, fish.life / 0.9f));
        int alpha = (int) (150f * clamp(fade, 0f, 1f));

        canvas.save();
        canvas.translate(fish.x, fish.y);
        canvas.scale(fish.direction, 1f);
        float wag = (float) Math.sin(fish.phase) * fish.size * 0.48f;
        paint.setShader(new LinearGradient(-fish.size, 0f, fish.size, 0f,
                withAlpha(blend(fish.color, Color.WHITE, 0.34f), alpha),
                withAlpha(fish.color, alpha), Shader.TileMode.CLAMP));
        canvas.drawOval(-fish.size, -fish.size * 0.52f,
                fish.size, fish.size * 0.52f, paint);
        paint.setShader(null);
        path.reset();
        path.moveTo(-fish.size * 0.88f, 0f);
        path.lineTo(-fish.size * 1.65f, -fish.size * 0.68f + wag);
        path.lineTo(-fish.size * 1.55f, fish.size * 0.68f + wag);
        path.close();
        paint.setColor(withAlpha(blend(fish.color, Color.WHITE, 0.12f), alpha));
        canvas.drawPath(path, paint);
        paint.setColor(withAlpha(Color.WHITE, Math.min(230, alpha + 55)));
        canvas.drawCircle(fish.size * 0.52f, -fish.size * 0.13f,
                Math.max(dp(0.7f), fish.size * 0.085f), paint);
        canvas.restore();
    }

    private void drawWormhole(Canvas canvas) {
        if (selectedTheme != ThemeData.ThemeKind.PLANET || !world.isWormholeActive()) return;
        float phase = world.wormholePhase();
        float visibility = (float) Math.sin(Math.PI * clamp(phase, 0f, 1f));
        float radius = dp(30f) * (0.88f + visibility * 0.18f);
        float cx = world.wormholeX();
        float cy = world.wormholeY();

        paint.setShader(new RadialGradient(cx, cy, radius * 1.35f,
                new int[]{withAlpha(Color.rgb(5, 6, 22), (int) (235 * visibility)),
                        withAlpha(Color.rgb(91, 57, 194), (int) (205 * visibility)),
                        withAlpha(Color.rgb(90, 176, 255), (int) (120 * visibility)),
                        Color.argb(0, 90, 176, 255)},
                new float[]{0f, 0.34f, 0.72f, 1f}, Shader.TileMode.CLAMP));
        canvas.drawCircle(cx, cy, radius * 1.35f, paint);
        paint.setShader(null);

        canvas.save();
        canvas.translate(cx, cy);
        canvas.rotate(phase * 820f);
        stroke.setPathEffect(null);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        for (int arm = 0; arm < 4; arm++) {
            canvas.save();
            canvas.rotate(arm * 90f);
            path.reset();
            path.moveTo(radius * 0.12f, 0f);
            path.cubicTo(radius * 0.30f, -radius * 0.16f,
                    radius * 0.58f, -radius * 0.52f,
                    radius * 1.12f, -radius * 0.22f);
            stroke.setStrokeWidth(dp(2.0f + arm * 0.25f));
            stroke.setColor(withAlpha(arm % 2 == 0
                    ? Color.rgb(190, 143, 255) : Color.rgb(96, 205, 255),
                    (int) (205 * visibility)));
            canvas.drawPath(path, stroke);
            canvas.restore();
        }
        paint.setColor(withAlpha(Color.rgb(2, 3, 14), (int) (245 * visibility)));
        canvas.drawCircle(0f, 0f, radius * 0.27f, paint);
        canvas.restore();
    }

    private void drawHud(Canvas canvas) {
        float top = dp(16f);
        float buttonSize = dp(42f);
        backRect.set(dp(13f), top, dp(13f) + buttonSize, top + buttonSize);
        restartRect.set(screenW - dp(13f) - buttonSize, top,
                screenW - dp(13f), top + buttonSize);
        guideRect.set(restartRect.left - dp(9f) - buttonSize, top,
                restartRect.left - dp(9f), top + buttonSize);
        drawCircleButton(canvas, backRect, "‹");
        if (replayMode) {
            guideRect.setEmpty();
            restartRect.setEmpty();
        } else {
            drawGuideToggleButton(canvas, guideRect);
            drawCircleButton(canvas, restartRect, "↻");
        }
        if (selectedTheme == ThemeData.ThemeKind.FOOD) {
            blessingRect.set(dp(13f), top + dp(51f),
                    Math.min(dp(137f), screenW * 0.40f), top + dp(91f));
            drawCandyBlessingTool(canvas, blessingRect);
        } else {
            blessingRect.setEmpty();
        }

        // 分数直接悬浮显示，不再绘制多余的卡片边框。
        float scoreX = screenW * 0.5f;
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_NORMAL);
        paint.setTextSize(dp(9.5f));
        paint.setColor(textSecondary());
        canvas.drawText("得分", scoreX, top + dp(9f), paint);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(25f));
        paint.setColor(textPrimary());
        if (shownScore != world.score()) {
            shownScore = world.score();
            scoreLabel = Integer.toString(shownScore);
        }
        canvas.drawText(scoreLabel, scoreX, top + dp(36f), paint);

        float infoTop = top + dp(53f);
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(10.5f));
        paint.setColor(textPrimary());
        int modeKey = selectedTheme.ordinal() * 8 + selectedMode.ordinal() * 4
                + (replayMode ? 2 : aiMode ? 1 : 0);
        if (shownModeKey != modeKey) {
            shownModeKey = modeKey;
            modeLabelCache = replayMode ? "最高分回放 · " + selectedTheme.title + " · "
                + (selectedMode == ThemeData.GameMode.RANDOM ? "随机" : "可视")
                : aiMode ? "AI助阵 · "
                + (selectedMode == ThemeData.GameMode.RANDOM ? "随机" : "可视")
                : selectedTheme.title + " · "
                + (selectedMode == ThemeData.GameMode.RANDOM ? "随机" : "可视");
        }
        canvas.drawText(modeLabelCache, screenW * 0.5f, infoTop, paint);
        if (shownBest != currentBest) {
            shownBest = currentBest;
            bestLabel = "最高 " + currentBest;
        }
        paint.setTypeface(FONT_NORMAL);
        paint.setTextSize(dp(9.2f));
        paint.setColor(textSecondary());
        canvas.drawText(replayMode ? "正在回放该地图最高分游戏中……"
                        : (aiMode ? "观赏演示，不计入最高分" : bestLabel),
                screenW * 0.5f, infoTop + dp(15f), paint);

        if (replayMode) return;
        if (selectedMode == ThemeData.GameMode.VISIBLE) {
            float nextX = screenW - dp(58f);
            float nextY = dp(90f);
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setTypeface(FONT_BOLD);
            paint.setTextSize(dp(8.5f));
            paint.setColor(textSecondary());
            canvas.drawText("下一个", nextX, nextY - dp(16f), paint);
            orbRenderer.setAnimationTime(visualClock + nextLevel * 0.47f);
            orbRenderer.draw(canvas, selectedTheme, nextLevel, nextX, nextY,
                    Math.min(dp(15f), world.radiusFor(nextLevel) * 0.60f), 0f, 255, true);
        } else {
            float qx = screenW - dp(58f);
            float qy = dp(89f);
            paint.setColor(withAlpha(textSecondary(), 48));
            canvas.drawCircle(qx, qy, dp(15f), paint);
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setTypeface(FONT_BOLD);
            paint.setTextSize(dp(15f));
            paint.setColor(textSecondary());
            canvas.drawText("?", qx, qy + dp(5f), paint);
        }
    }

    private void drawCircleButton(Canvas canvas, RectF rect, String symbol) {
        drawGlassPanel(canvas, rect, 0.75f, rect.width() * 0.5f);
        paint.setShader(null);
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(symbol.equals("‹") ? dp(30f) : dp(20f));
        paint.setColor(textPrimary());
        canvas.drawText(symbol, rect.centerX(), rect.centerY() + (symbol.equals("‹") ? dp(8f) : dp(6f)), paint);
    }

    private void drawGuideToggleButton(Canvas canvas, RectF rect) {
        drawGlassPanel(canvas, rect, guideEnabled ? 0.92f : 0.72f, rect.width() * 0.5f);
        float cx = rect.centerX();
        if (guideEnabled) {
            paint.setShader(null);
            paint.setColor(withAlpha(accentColor(), 34));
            canvas.drawCircle(cx, rect.centerY(), rect.width() * 0.42f, paint);
            stroke.setStrokeWidth(dp(1.4f));
            stroke.setColor(withAlpha(accentColor(), 205));
            canvas.drawCircle(cx, rect.centerY(), rect.width() * 0.42f, stroke);
        }
        int iconColor = guideEnabled ? accentColor() : textSecondary();
        paint.setColor(withAlpha(iconColor, 235));
        canvas.drawCircle(cx, rect.top + dp(10.5f), dp(3.1f), paint);
        stroke.setStrokeWidth(dp(1.25f));
        stroke.setColor(withAlpha(iconColor, 220));
        stroke.setPathEffect(guideDash);
        canvas.drawLine(cx, rect.top + dp(16f), cx, rect.bottom - dp(8f), stroke);
        stroke.setPathEffect(null);
    }

    private void drawCandyBlessingTool(Canvas canvas, RectF rect) {
        drawGlassPanel(canvas, rect, candyBlessingArmed ? 0.96f : 0.78f, dp(14f));
        if (candyBlessingArmed) {
            float pulse = 0.72f + 0.28f * (float) Math.sin(visualClock * 5.2f);
            stroke.setShader(null);
            stroke.setPathEffect(null);
            stroke.setStrokeWidth(dp(2f));
            stroke.setColor(withAlpha(accentColor(), (int) (190 + 55 * pulse)));
            canvas.drawRoundRect(rect, dp(14f), dp(14f), stroke);
        }
        orbRenderer.setAnimationTime(visualClock);
        orbRenderer.draw(canvas, ThemeData.ThemeKind.FOOD, 0,
                rect.left + dp(19f), rect.centerY(), dp(10.5f), 0f,
                candyBlessingCount > 0 ? 255 : 120, true);
        paint.setShader(null);
        paint.setTextAlign(Paint.Align.LEFT);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(10.5f));
        paint.setColor(candyBlessingCount > 0 ? textPrimary() : withAlpha(textSecondary(), 175));
        canvas.drawText("糖果祝福 ×" + candyBlessingCount,
                rect.left + dp(36f), rect.top + dp(16f), paint);
        paint.setTypeface(FONT_NORMAL);
        paint.setTextSize(dp(8.2f));
        paint.setColor(textSecondary());
        String hint = candyBlessingArmed ? "点一个美食消除"
                : (candyBlessingCount > 0 ? "点击选择道具" : "合成披萨获得");
        canvas.drawText(hint, rect.left + dp(36f), rect.top + dp(31f), paint);
    }

    private void drawWorldObjects(Canvas canvas) {
        for (GameWorld.Body body : world.bodies()) {
            // 松手后先保持与手持预览完全相同的外观，再平滑接入碰撞形变。
            // 这样不会因第一帧的旋转/缩放重采样而产生“透明度闪一下”的错觉。
            float visualBlend = clamp((body.age - 0.10f) / 0.16f, 0f, 1f);
            visualBlend = visualBlend * visualBlend * (3f - 2f * visualBlend);
            float squash = body.squash * visualBlend;
            float absorbScale = 1f;
            if (body.beingAbsorbed) {
                float ratio = clamp(body.absorbAge / 0.95f, 0f, 1f);
                float eased = ratio * ratio * (3f - 2f * ratio);
                absorbScale = 1f - eased * 0.90f;
            }
            float visualAngle = selectedTheme == ThemeData.ThemeKind.JELLYFISH
                    ? smoothJellyVisualAngle(body) * visualBlend : body.angle * visualBlend;
            float driftX = 0f;
            float driftY = 0f;
            float jellyPhaseOffset = 0f;
            if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) {
                // 以极小幅度表现水母生命感；物理圆心仍保持稳定，仅合成判定会参考这份微漂移。
                jellyPhaseOffset = (body.id % 97L) * 0.6180339f;
                float lifePhase = body.age * (0.43f + (body.id % 5L) * 0.018f)
                        + jellyPhaseOffset;
                // 与物理合成判定共用同一偏移，恢复存档后也不会突然换相位。
                driftX = body.mergeOffsetX;
                driftY = body.mergeOffsetY;
                visualAngle += (float) Math.sin(lifePhase * 0.61f) * 0.012f;
            }
            canvas.save();
            canvas.translate(body.x + driftX + body.mergeVisualOffsetX,
                    body.y + driftY + body.mergeVisualOffsetY);
            float mergeProgress = body.mergeVisualProgress;
            if (mergeProgress > 0f) {
                drawMergeAttractionGlow(canvas, body.radius, mergeProgress);
            }
            float waterTension = selectedTheme == ThemeData.ThemeKind.WATER
                    ? body.waterTension * visualBlend : 0f;
            float mergePulse = mergeProgress > 0f
                    ? (float) Math.sin(mergeProgress * Math.PI) * 0.022f : 0f;
            canvas.scale((1f + squash + waterTension + mergePulse) * absorbScale,
                    (1f - squash - waterTension * 0.78f - mergePulse * 0.55f) * absorbScale);
            orbRenderer.setAnimationTime(visualClock + jellyPhaseOffset);
            orbRenderer.draw(canvas, selectedTheme, body.level, 0f, 0f,
                    body.radius, visualAngle, 255, false);
            if (selectedTheme == ThemeData.ThemeKind.WATER) {
                drawSurfaceTensionSheen(canvas, body.radius, waterTension);
            }
            if (selectedTheme == ThemeData.ThemeKind.FOOD && candyBlessingArmed) {
                drawCandyTargetOutline(canvas, body.radius);
            }
            canvas.restore();
        }
    }

    private void drawMergeAttractionGlow(Canvas canvas, float radius, float progress) {
        float pulse = (float) Math.sin(clamp(progress, 0f, 1f) * Math.PI);
        if (pulse <= 0.01f) return;
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeWidth(Math.max(dp(0.9f), radius * 0.018f));
        stroke.setColor(Color.argb((int) (18f + pulse * 66f), 255, 248, 224));
        canvas.drawCircle(0f, 0f, radius * (1.035f + pulse * 0.055f), stroke);

        paint.setShader(null);
        paint.setStyle(Paint.Style.FILL);
        paint.setColor(Color.argb((int) (pulse * 24f), 255, 255, 255));
        canvas.drawCircle(0f, 0f, radius * (0.88f + pulse * 0.05f), paint);
    }

    private void drawSurfaceTensionSheen(Canvas canvas, float radius, float tension) {
        float response = clamp(Math.abs(tension) / 0.075f, 0f, 1f);
        if (response < 0.045f) return;
        float ringRadius = radius * (0.73f + response * 0.035f);
        tempRect.set(-ringRadius, -ringRadius, ringRadius, ringRadius);
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeWidth(Math.max(dp(0.8f), radius * (0.016f + response * 0.010f)));
        stroke.setColor(Color.argb((int) (42 + response * 116f), 241, 254, 255));
        float start = tension >= 0f ? -38f : 52f;
        canvas.drawArc(tempRect, start, 72f, false, stroke);
        canvas.drawArc(tempRect, start + 180f, 72f, false, stroke);
    }

    private void drawCandyTargetOutline(Canvas canvas, float radius) {
        float haloRadius = radius + dp(4.2f);
        tempRect.set(-haloRadius, -haloRadius, haloRadius, haloRadius);
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeWidth(dp(3.0f));
        float phase = visualClock * 74f;
        for (int i = 0; i < CANDY_OUTLINE_COLORS.length; i++) {
            stroke.setColor(withAlpha(CANDY_OUTLINE_COLORS[i], 235));
            canvas.drawArc(tempRect, phase + i * 90f, 63f, false, stroke);
        }
        stroke.setStrokeWidth(dp(1.1f));
        stroke.setColor(Color.argb(210, 255, 255, 255));
        canvas.drawCircle(0f, 0f, radius + dp(1.8f), stroke);
    }

    private float smoothJellyVisualAngle(GameWorld.Body body) {
        float raw = body.angle;
        if (!body.jellyAngleInitialized) {
            body.jellyLastRawAngle = raw;
            body.jellyDesiredAngle = raw * 0.10f;
            body.jellyDisplayAngle = body.jellyDesiredAngle;
            body.jellyAngleInitialized = true;
        } else {
            float delta = raw - body.jellyLastRawAngle;
            float twoPi = (float) (Math.PI * 2.0);
            if (delta > Math.PI) delta -= twoPi;
            if (delta < -Math.PI) delta += twoPi;
            body.jellyDesiredAngle += delta * 0.10f;
        }
        // 连续插值到目标朝向，物理角度跨越 ±π 时也不会瞬间翻向另一边。
        float blend = 1f - (float) Math.pow(0.885, frameDelta * 60f);
        body.jellyDisplayAngle += (body.jellyDesiredAngle - body.jellyDisplayAngle) * blend;
        body.jellyLastRawAngle = raw;
        return body.jellyDisplayAngle;
    }

    private void clearJellyOrientationState() {
        for (GameWorld.Body body : world.bodies()) body.jellyAngleInitialized = false;
    }

    private void drawHeldObject(Canvas canvas) {
        if (!readyToDrop || world.isGameOver()) return;
        float radius = world.radiusFor(currentLevel);
        heldX = clamp(heldX, worldLeft + radius, worldRight - radius);
        // 和物理世界使用完全相同的出生位置与角度，松手前后不会跳位或闪一下。
        float y = world.spawnYFor(currentLevel);

        if (guideEnabled) {
            stroke.setStrokeWidth(dp(1f));
            stroke.setColor(withAlpha(containerLine(), 112));
            stroke.setPathEffect(guideDash);
            canvas.drawLine(heldX, y + radius * 0.80f, heldX, worldBottom - dp(8f), stroke);
            stroke.setPathEffect(null);
        }

        boolean crowded = world.isCrowdedNearSpawn(heldX, radius);
        orbRenderer.setAnimationTime(visualClock + currentLevel * 0.39f);
        orbRenderer.draw(canvas, selectedTheme, currentLevel, heldX, y, radius,
                0f, 255, true);
        if (crowded && !aiMode) {
            stroke.setShader(null);
            stroke.setStrokeWidth(dp(1.4f));
            stroke.setColor(Color.argb(180, 255, 92, 92));
            canvas.drawCircle(heldX, y, radius + dp(3f), stroke);
        }

        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(9.5f));
        paint.setColor(withAlpha(textPrimary(), 205));
        canvas.drawText(ThemeData.name(selectedTheme, currentLevel), heldX,
                Math.min(activeWarningLine() - dp(9f), y + radius + dp(13f)), paint);
    }

    private void drawParticles(Canvas canvas) {
        for (GameWorld.Particle particle : world.particles()) {
            float ratio = particle.life / particle.maxLife;
            int color = ThemeData.primary(selectedTheme, particle.level);
            paint.setShader(null);
            if (selectedTheme == ThemeData.ThemeKind.WATER) {
                float bubbleRadius = particle.size * 1.55f;
                paint.setColor(withAlpha(color, (int) (46 * ratio)));
                canvas.drawCircle(particle.x, particle.y, bubbleRadius, paint);
                stroke.setShader(null);
                stroke.setPathEffect(null);
                stroke.setStrokeWidth(Math.max(dp(0.65f), particle.size * 0.18f));
                stroke.setColor(Color.argb((int) (178 * ratio), 224, 250, 255));
                canvas.drawCircle(particle.x, particle.y, bubbleRadius, stroke);
                paint.setColor(Color.argb((int) (225 * ratio), 255, 255, 255));
                canvas.drawCircle(particle.x - bubbleRadius * 0.28f,
                        particle.y - bubbleRadius * 0.30f,
                        Math.max(dp(0.45f), bubbleRadius * 0.13f), paint);
            } else {
                paint.setColor(withAlpha(color, (int) (105 * ratio)));
                canvas.drawCircle(particle.x, particle.y, particle.size * 1.8f, paint);
                paint.setColor(withAlpha(Color.WHITE, (int) (230 * ratio)));
                canvas.drawCircle(particle.x, particle.y, particle.size * 0.58f, paint);
            }
        }
        paint.setShader(null);
    }

    private void drawScorePopups(Canvas canvas) {
        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_BOLD);
        for (ScorePopup popup : scorePopups) {
            int alpha = (int) (255 * Math.min(1f, popup.life / 0.30f));
            paint.setTextSize(dp(popup.announcement ? 17f : 15f));
            paint.setColor(withAlpha(Color.BLACK, (int) (alpha * 0.42f)));
            canvas.drawText(popup.text, popup.x + dp(0.7f), popup.y + dp(1.2f), paint);
            int color = popup.announcement
                    ? (usesLightPanels() ? accentColor()
                    : (selectedTheme == ThemeData.ThemeKind.BACTERIA
                    ? Color.rgb(168, 255, 219) : Color.rgb(219, 207, 255)))
                    : Color.WHITE;
            paint.setColor(withAlpha(color, alpha));
            canvas.drawText(popup.text, popup.x, popup.y, paint);
        }
    }

    private void drawGameOverOverlay(Canvas canvas) {
        paint.setShader(null);
        paint.setColor(Color.argb(166, 3, 8, 20));
        canvas.drawRect(0f, 0f, screenW, screenH, paint);

        float panelW = Math.min(screenW - dp(34f), dp(340f));
        float panelH = dp(330f);
        float cx = screenW * 0.5f;
        float top = screenH * 0.5f - panelH * 0.5f;
        tempRect.set(cx - panelW * 0.5f, top, cx + panelW * 0.5f, top + panelH);
        if (selectedTheme == ThemeData.ThemeKind.FRUIT) {
            paint.setColor(Color.argb(246, 255, 249, 238));
        } else if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) {
            paint.setColor(Color.argb(247, 224, 248, 252));
        } else if (selectedTheme == ThemeData.ThemeKind.FOOD) {
            paint.setColor(Color.argb(247, 255, 244, 228));
        } else if (selectedTheme == ThemeData.ThemeKind.BACTERIA) {
            paint.setColor(Color.argb(245, 18, 61, 68));
        } else if (selectedTheme == ThemeData.ThemeKind.WATER) {
            paint.setColor(Color.argb(247, 225, 249, 255));
        } else {
            paint.setColor(Color.argb(244, 26, 34, 83));
        }
        canvas.drawRoundRect(tempRect, dp(26f), dp(26f), paint);
        stroke.setStrokeWidth(dp(1.5f));
        stroke.setColor(withAlpha(accentColor(), 180));
        canvas.drawRoundRect(tempRect, dp(26f), dp(26f), stroke);

        float iconR = dp(42f);
        int showcaseLevel = Math.max(4, world.highestLevel());
        orbRenderer.setAnimationTime(visualClock + showcaseLevel * 0.43f);
        orbRenderer.draw(canvas, selectedTheme, showcaseLevel, cx, top + dp(68f),
                iconR, 0f, 255, true);

        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(25f));
        paint.setColor(textPrimary());
        canvas.drawText("本局结束", cx, top + dp(129f), paint);
        paint.setTypeface(FONT_NORMAL);
        paint.setTextSize(dp(11.5f));
        paint.setColor(textSecondary());
        canvas.drawText("最高合成：" + ThemeData.name(selectedTheme, world.highestLevel()),
                cx, top + dp(153f), paint);

        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(39f));
        paint.setColor(accentColor());
        canvas.drawText(String.valueOf(world.score()), cx, top + dp(207f), paint);
        paint.setTypeface(FONT_NORMAL);
        paint.setTextSize(dp(10.5f));
        paint.setColor(textSecondary());
        canvas.drawText(aiMode ? "AI演示分数，不计入纪录" : "本模式最高分 " + currentBest,
                cx, top + dp(229f), paint);

        overlayRestartRect.set(tempRect.left + dp(22f), top + dp(251f),
                tempRect.right - dp(22f), top + dp(297f));
        paint.setShader(new LinearGradient(overlayRestartRect.left, overlayRestartRect.top,
                overlayRestartRect.right, overlayRestartRect.bottom,
                accentColor(), blend(accentColor(), Color.WHITE, 0.16f), Shader.TileMode.CLAMP));
        canvas.drawRoundRect(overlayRestartRect, dp(16f), dp(16f), paint);
        paint.setShader(null);
        paint.setTextSize(dp(15f));
        paint.setTypeface(FONT_BOLD);
        paint.setColor(usesLightPanels() ? Color.WHITE : Color.rgb(13, 20, 52));
        canvas.drawText("再来一局", cx, overlayRestartRect.centerY() + dp(5f), paint);

        overlayMenuRect.set(tempRect.left + dp(22f), top + dp(302f),
                tempRect.right - dp(22f), top + dp(326f));
        paint.setTextSize(dp(11f));
        paint.setColor(textSecondary());
        canvas.drawText("返回主题选择", cx, overlayMenuRect.centerY() + dp(4f), paint);
    }

    private void drawRestartConfirmation(Canvas canvas) {
        paint.setShader(null);
        paint.setColor(Color.argb(148, 4, 9, 22));
        canvas.drawRect(0f, 0f, screenW, screenH, paint);

        float panelW = Math.min(screenW - dp(42f), dp(310f));
        float panelH = dp(176f);
        float cx = screenW * 0.5f;
        float top = screenH * 0.5f - panelH * 0.5f;
        tempRect.set(cx - panelW * 0.5f, top, cx + panelW * 0.5f, top + panelH);
        if (selectedTheme == ThemeData.ThemeKind.FRUIT) {
            paint.setColor(Color.rgb(255, 250, 240));
        } else if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) {
            paint.setColor(Color.rgb(229, 249, 253));
        } else if (selectedTheme == ThemeData.ThemeKind.FOOD) {
            paint.setColor(Color.rgb(255, 246, 228));
        } else if (selectedTheme == ThemeData.ThemeKind.BACTERIA) {
            paint.setColor(Color.rgb(22, 72, 77));
        } else if (selectedTheme == ThemeData.ThemeKind.WATER) {
            paint.setColor(Color.rgb(229, 249, 255));
        } else {
            paint.setColor(Color.rgb(31, 40, 94));
        }
        canvas.drawRoundRect(tempRect, dp(24f), dp(24f), paint);
        stroke.setStrokeWidth(dp(1.5f));
        stroke.setColor(withAlpha(accentColor(), 190));
        canvas.drawRoundRect(tempRect, dp(24f), dp(24f), stroke);

        paint.setTextAlign(Paint.Align.CENTER);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(20f));
        paint.setColor(textPrimary());
        canvas.drawText("确认重新开始吗？", cx, top + dp(47f), paint);
        paint.setTypeface(FONT_NORMAL);
        paint.setTextSize(dp(11f));
        paint.setColor(textSecondary());
        canvas.drawText("当前这一局的进度将不会保留", cx, top + dp(72f), paint);

        float gap = dp(10f);
        float side = dp(18f);
        float buttonTop = top + dp(106f);
        float buttonW = (panelW - side * 2f - gap) * 0.5f;
        confirmNoRect.set(tempRect.left + side, buttonTop,
                tempRect.left + side + buttonW, buttonTop + dp(48f));
        confirmYesRect.set(confirmNoRect.right + gap, buttonTop,
                tempRect.right - side, buttonTop + dp(48f));

        paint.setColor(withAlpha(textSecondary(), usesLightPanels() ? 24 : 38));
        canvas.drawRoundRect(confirmNoRect, dp(15f), dp(15f), paint);
        stroke.setStrokeWidth(dp(1f));
        stroke.setColor(withAlpha(textSecondary(), 105));
        canvas.drawRoundRect(confirmNoRect, dp(15f), dp(15f), stroke);

        // “否”按钮使用低透明度填充；切换到“是”按钮渐变前必须恢复满 alpha。
        // 否则 Paint 的低 alpha 会继续乘到 Shader 上，导致主按钮看起来近乎透明。
        paint.setAlpha(255);
        paint.setShader(new LinearGradient(confirmYesRect.left, confirmYesRect.top,
                confirmYesRect.right, confirmYesRect.bottom,
                accentColor(), blend(accentColor(), Color.WHITE, 0.18f), Shader.TileMode.CLAMP));
        canvas.drawRoundRect(confirmYesRect, dp(15f), dp(15f), paint);
        paint.setShader(null);
        paint.setAlpha(255);

        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(14f));
        paint.setColor(textPrimary());
        canvas.drawText("否", confirmNoRect.centerX(), confirmNoRect.centerY() + dp(5f), paint);
        paint.setColor(usesLightPanels() ? Color.WHITE : Color.rgb(15, 22, 52));
        canvas.drawText("是", confirmYesRect.centerX(), confirmYesRect.centerY() + dp(5f), paint);
    }

    private void drawBackground(Canvas canvas, ThemeData.ThemeKind theme, boolean menu) {
        int width = getWidth();
        int height = getHeight();
        if (width <= 0 || height <= 0) return;
        boolean stale = backgroundCache == null
                || backgroundCache.isRecycled()
                || backgroundCache.getWidth() != width
                || backgroundCache.getHeight() != height
                || backgroundTheme != theme
                || backgroundMenu != menu;
        if (stale) {
            if (android.os.SystemClock.uptimeMillis() < cacheRetryAfter) {
                renderBackground(canvas, theme, menu);
                return;
            }
            clearBackgroundCache();
            try {
                backgroundCache = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
            } catch (OutOfMemoryError error) {
                cacheRetryAfter = android.os.SystemClock.uptimeMillis() + 5000L;
                // 低内存后暂缓重试，避免每帧重新触发一次 OOM。
                renderBackground(canvas, theme, menu);
                return;
            }
            renderBackground(new Canvas(backgroundCache), theme, menu);
            backgroundTheme = theme;
            backgroundMenu = menu;
        }
        canvas.drawBitmap(backgroundCache, 0f, 0f, null);
    }

    private void renderBackground(Canvas canvas, ThemeData.ThemeKind theme, boolean menu) {
        // 背景缓存也始终从满透明度状态生成，杜绝切换页面后继承旧画笔 alpha。
        paint.setAlpha(255);
        stroke.setAlpha(255);
        int topColor;
        int bottomColor;
        switch (theme) {
            case JELLYFISH:
                topColor = Color.rgb(183, 235, 246);
                bottomColor = Color.rgb(50, 143, 180);
                break;
            case PLANET:
                topColor = Color.rgb(73, 88, 160);
                bottomColor = Color.rgb(29, 32, 82);
                break;
            case FOOD:
                topColor = Color.rgb(255, 239, 218);
                bottomColor = Color.rgb(245, 169, 151);
                break;
            case BACTERIA:
                topColor = Color.rgb(30, 104, 105);
                bottomColor = Color.rgb(13, 48, 68);
                break;
            case WATER:
                topColor = Color.rgb(218, 249, 255);
                bottomColor = Color.rgb(77, 175, 218);
                break;
            case FRUIT:
            default:
                topColor = Color.rgb(255, 248, 234);
                bottomColor = Color.rgb(245, 218, 183);
                break;
        }
        paint.setShader(new LinearGradient(0f, 0f, 0f, screenH, topColor, bottomColor, Shader.TileMode.CLAMP));
        canvas.drawRect(0f, 0f, screenW, screenH, paint);
        paint.setShader(null);

        if (theme == ThemeData.ThemeKind.FRUIT) {
            drawFruitBackground(canvas, menu);
        } else if (theme == ThemeData.ThemeKind.JELLYFISH) {
            drawOceanBackground(canvas, menu);
        } else if (theme == ThemeData.ThemeKind.FOOD) {
            drawFoodBackground(canvas, menu);
        } else if (theme == ThemeData.ThemeKind.BACTERIA) {
            drawBacteriaBackground(canvas, menu);
        } else if (theme == ThemeData.ThemeKind.WATER) {
            drawWaterBackground(canvas, menu);
        } else {
            drawSpaceBackground(canvas, menu);
        }
    }

    private void clearBackgroundCache() {
        // 放弃引用即可；不要回收仍可能被 RenderThread 的显示列表使用的位图。
        backgroundCache = null;
        backgroundTheme = null;
    }

    private void drawFruitBackground(Canvas canvas, boolean menu) {
        paint.setColor(Color.argb(24, 255, 255, 255));
        for (int i = 0; i < 12; i++) {
            float x = ((i * 83) % 101) / 101f * screenW;
            float y = ((i * 137 + 29) % 211) / 211f * screenH;
            float r = dp(18f + (i % 4) * 8f);
            canvas.drawCircle(x, y, r, paint);
        }
        paint.setColor(Color.argb(menu ? 34 : 20, 78, 139, 63));
        for (int i = 0; i < 7; i++) {
            float x = (i % 2 == 0 ? dp(8f) : screenW - dp(8f));
            float y = dp(90f + i * 126f);
            canvas.save();
            canvas.rotate(i % 2 == 0 ? -28f : 152f, x, y);
            path.reset();
            path.moveTo(x, y - dp(28f));
            path.cubicTo(x + dp(23f), y - dp(9f), x + dp(10f), y + dp(17f), x, y + dp(27f));
            path.cubicTo(x - dp(15f), y + dp(11f), x - dp(13f), y - dp(14f), x, y - dp(28f));
            path.close();
            canvas.drawPath(path, paint);
            stroke.setShader(null);
            stroke.setPathEffect(null);
            stroke.setStrokeWidth(dp(0.85f));
            stroke.setColor(Color.argb(menu ? 45 : 27, 67, 122, 55));
            path.reset();
            path.moveTo(x, y + dp(28f));
            path.quadTo(x + dp(2f), y, x, y - dp(25f));
            canvas.drawPath(path, stroke);
            for (int vein = -2; vein <= 2; vein++) {
                float vy = y + dp(vein * 7f);
                canvas.drawLine(x, vy + dp(5f), x + dp(7f), vy - dp(2f), stroke);
                canvas.drawLine(x, vy + dp(3f), x - dp(5f), vy - dp(4f), stroke);
            }
            canvas.restore();
        }
    }

    private void drawOceanBackground(Canvas canvas, boolean menu) {
        // 水面天光与光柱均使用“同色透明端点”，避免透明黑插值产生暗带或闪色。
        float glowRadius = Math.max(screenW * 0.82f, screenH * 0.42f);
        paint.setShader(new RadialGradient(screenW * 0.16f, screenH * 0.03f, glowRadius,
                Color.argb(menu ? 150 : 112, 245, 255, 255),
                Color.argb(0, 245, 255, 255), Shader.TileMode.CLAMP));
        canvas.drawCircle(screenW * 0.16f, screenH * 0.03f, glowRadius, paint);

        paint.setShader(new LinearGradient(screenW * 0.12f, 0f, screenW * 0.72f, screenH,
                Color.argb(menu ? 64 : 42, 219, 252, 255),
                Color.argb(0, 219, 252, 255), Shader.TileMode.CLAMP));
        path.reset();
        path.moveTo(screenW * 0.04f, 0f);
        path.lineTo(screenW * 0.31f, 0f);
        path.lineTo(screenW * 0.78f, screenH);
        path.lineTo(screenW * 0.56f, screenH);
        path.close();
        canvas.drawPath(path, paint);
        paint.setShader(null);

        stroke.setShader(null);
        stroke.setStrokeWidth(dp(1.0f));
        stroke.setColor(Color.argb(menu ? 40 : 27, 231, 255, 255));
        for (int i = 0; i < 8; i++) {
            float y = screenH * (0.18f + i * 0.105f);
            float shift = (i % 2 == 0 ? -0.08f : 0.06f) * screenW;
            path.reset();
            path.moveTo(-screenW * 0.12f, y);
            path.cubicTo(screenW * 0.18f + shift, y - dp(11f),
                    screenW * 0.58f + shift, y + dp(12f),
                    screenW * 1.12f, y - dp(2f));
            canvas.drawPath(path, stroke);
        }

        for (int i = 0; i < 34; i++) {
            float x = ((i * 67 + 13) % 101) / 101f * screenW;
            float y = ((i * 127 + 51) % 211) / 211f * screenH;
            float r = dp(1.2f + (i % 5) * 0.82f);
            paint.setColor(Color.argb(18 + (i % 4) * 8, 238, 255, 255));
            canvas.drawCircle(x, y, r, paint);
            stroke.setStrokeWidth(dp(0.8f));
            stroke.setColor(Color.argb(66, 228, 253, 255));
            canvas.drawCircle(x, y, r, stroke);
        }
        drawSeagrass(canvas, menu);
    }

    private void drawSeagrass(Canvas canvas, boolean menu) {
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        for (int cluster = 0; cluster < 4; cluster++) {
            float cx = screenW * (cluster < 2 ? 0.03f + cluster * 0.07f : 0.85f + (cluster - 2) * 0.09f);
            for (int leaf = 0; leaf < 5; leaf++) {
                float h = dp(28f + ((cluster * 17 + leaf * 11) % 39));
                float tilt = dp((leaf - 2) * 5f);
                stroke.setStrokeWidth(dp(2.2f + leaf % 2));
                stroke.setColor(Color.argb(menu ? 32 : 23, 13, 108, 126));
                path.reset();
                path.moveTo(cx, screenH + dp(2f));
                path.cubicTo(cx + tilt * 0.1f, screenH - h * 0.36f,
                        cx + tilt - dp(8f), screenH - h * 0.7f, cx + tilt, screenH - h);
                canvas.drawPath(path, stroke);
            }
        }
    }

    private void drawSpaceBackground(Canvas canvas, boolean menu) {
        float nebulaRadius = Math.max(screenW * 0.72f, screenH * 0.34f);
        paint.setShader(new RadialGradient(screenW * 0.84f, screenH * 0.22f,
                nebulaRadius,
                Color.argb(menu ? 110 : 76, 190, 112, 244),
                Color.argb(0, 190, 112, 244), Shader.TileMode.CLAMP));
        canvas.drawCircle(screenW * 0.84f, screenH * 0.22f, nebulaRadius, paint);
        paint.setShader(new RadialGradient(screenW * 0.08f, screenH * 0.72f,
                nebulaRadius * 0.88f,
                Color.argb(menu ? 76 : 50, 69, 205, 235),
                Color.argb(0, 69, 205, 235), Shader.TileMode.CLAMP));
        canvas.drawCircle(screenW * 0.08f, screenH * 0.72f, nebulaRadius * 0.88f, paint);
        paint.setShader(null);

        for (int i = 0; i < 82; i++) {
            float x = ((i * 73 + 19) % 211) / 211f * screenW;
            float y = ((i * 131 + 7) % 307) / 307f * screenH;
            float r = dp(0.48f + (i % 5) * 0.19f);
            int a = 96 + (i % 6) * 25;
            int starColor = i % 9 == 0 ? Color.rgb(196, 235, 255)
                    : (i % 13 == 0 ? Color.rgb(255, 224, 184) : Color.rgb(235, 240, 255));
            paint.setColor(withAlpha(starColor, Math.min(255, a)));
            canvas.drawCircle(x, y, r, paint);
            if (i % 17 == 0) {
                stroke.setStrokeWidth(dp(0.65f));
                stroke.setColor(withAlpha(starColor, 92));
                canvas.drawLine(x - r * 3f, y, x + r * 3f, y, stroke);
                canvas.drawLine(x, y - r * 3f, x, y + r * 3f, stroke);
            }
        }
    }

    private void drawFoodBackground(Canvas canvas, boolean menu) {
        float glow = Math.max(screenW * 0.78f, screenH * 0.38f);
        paint.setShader(new RadialGradient(screenW * 0.18f, screenH * 0.05f, glow,
                Color.argb(menu ? 150 : 105, 255, 255, 238),
                Color.argb(0, 255, 255, 238), Shader.TileMode.CLAMP));
        canvas.drawCircle(screenW * 0.18f, screenH * 0.05f, glow, paint);
        paint.setShader(null);

        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeWidth(dp(2.2f));
        for (int i = 0; i < 34; i++) {
            float x = ((i * 71 + 17) % 211) / 211f * screenW;
            float y = ((i * 137 + 43) % 307) / 307f * screenH;
            int color = FOOD_CONFETTI_COLORS[i % FOOD_CONFETTI_COLORS.length];
            if (i % 3 == 0) {
                paint.setColor(withAlpha(color, menu ? 64 : 38));
                canvas.drawCircle(x, y, dp(2.1f + (i % 4) * 0.45f), paint);
            } else {
                stroke.setColor(withAlpha(color, menu ? 72 : 42));
                float dx = dp(3f + (i % 3));
                canvas.drawLine(x - dx, y - dx * 0.45f, x + dx, y + dx * 0.45f, stroke);
            }
        }

        paint.setColor(Color.argb(menu ? 28 : 17, 255, 255, 255));
        for (int i = 0; i < 8; i++) {
            float x = (i % 2 == 0 ? dp(5f) : screenW - dp(5f));
            float y = dp(105f + i * 105f);
            canvas.drawCircle(x, y, dp(22f + (i % 3) * 7f), paint);
        }
    }

    private void drawBacteriaBackground(Canvas canvas, boolean menu) {
        float glow = Math.max(screenW * 0.76f, screenH * 0.34f);
        paint.setShader(new RadialGradient(screenW * 0.12f, screenH * 0.12f, glow,
                Color.argb(menu ? 105 : 72, 80, 241, 198),
                Color.argb(0, 80, 241, 198), Shader.TileMode.CLAMP));
        canvas.drawCircle(screenW * 0.12f, screenH * 0.12f, glow, paint);
        paint.setShader(new RadialGradient(screenW * 0.92f, screenH * 0.70f, glow * 0.82f,
                Color.argb(menu ? 72 : 44, 122, 106, 239),
                Color.argb(0, 122, 106, 239), Shader.TileMode.CLAMP));
        canvas.drawCircle(screenW * 0.92f, screenH * 0.70f, glow * 0.82f, paint);
        paint.setShader(null);

        stroke.setStrokeWidth(dp(0.9f));
        for (int i = 0; i < 23; i++) {
            float x = ((i * 79 + 31) % 223) / 223f * screenW;
            float y = ((i * 149 + 19) % 313) / 313f * screenH;
            float radius = dp(3.5f + (i % 6) * 1.6f);
            int color = i % 3 == 0 ? Color.rgb(169, 255, 139)
                    : (i % 3 == 1 ? Color.rgb(87, 237, 215) : Color.rgb(192, 142, 255));
            paint.setColor(withAlpha(color, menu ? 35 : 23));
            canvas.drawCircle(x, y, radius, paint);
            stroke.setColor(withAlpha(color, menu ? 92 : 55));
            canvas.drawCircle(x, y, radius, stroke);
            paint.setColor(withAlpha(Color.WHITE, menu ? 82 : 48));
            canvas.drawCircle(x - radius * 0.28f, y - radius * 0.31f,
                    Math.max(dp(0.7f), radius * 0.13f), paint);
        }
    }

    private void drawWaterBackground(Canvas canvas, boolean menu) {
        float glow = Math.max(screenW * 0.86f, screenH * 0.42f);
        paint.setShader(new RadialGradient(screenW * 0.17f, screenH * 0.02f, glow,
                Color.argb(menu ? 198 : 142, 255, 255, 255),
                Color.argb(0, 255, 255, 255), Shader.TileMode.CLAMP));
        canvas.drawCircle(screenW * 0.17f, screenH * 0.02f, glow, paint);
        paint.setShader(null);

        // 静态涟漪由背景缓存复用，不做逐帧分配；水滴自身承担动态表面张力动画。
        stroke.setShader(null);
        stroke.setPathEffect(null);
        stroke.setStrokeWidth(dp(1.15f));
        for (int i = 0; i < 10; i++) {
            float cx = ((i * 83 + 17) % 211) / 211f * screenW;
            float cy = ((i * 139 + 41) % 307) / 307f * screenH;
            float radius = dp(13f + (i % 4) * 9f);
            tempRect.set(cx - radius * 1.65f, cy - radius * 0.52f,
                    cx + radius * 1.65f, cy + radius * 0.52f);
            stroke.setColor(Color.argb(menu ? 54 : 34, 230, 253, 255));
            canvas.drawOval(tempRect, stroke);
        }

        for (int i = 0; i < 30; i++) {
            float x = ((i * 71 + 29) % 223) / 223f * screenW;
            float y = ((i * 151 + 11) % 313) / 313f * screenH;
            float radius = dp(1.8f + (i % 6) * 0.78f);
            paint.setColor(Color.argb(menu ? 42 : 26, 245, 255, 255));
            canvas.drawCircle(x, y, radius, paint);
            stroke.setStrokeWidth(dp(0.8f));
            stroke.setColor(Color.argb(menu ? 96 : 58, 224, 250, 255));
            canvas.drawCircle(x, y, radius, stroke);
            paint.setColor(Color.argb(menu ? 142 : 86, 255, 255, 255));
            canvas.drawCircle(x - radius * 0.30f, y - radius * 0.31f,
                    Math.max(dp(0.55f), radius * 0.17f), paint);
        }
    }

    private void drawGlassPanel(Canvas canvas, RectF rect, float opacity, float radius) {
        int color;
        if (selectedTheme == ThemeData.ThemeKind.FRUIT) {
            color = Color.argb((int) (255 * opacity), 255, 252, 246);
        } else if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) {
            color = Color.argb((int) (230 * opacity), 239, 252, 255);
        } else if (selectedTheme == ThemeData.ThemeKind.FOOD) {
            color = Color.argb((int) (246 * opacity), 255, 249, 235);
        } else if (selectedTheme == ThemeData.ThemeKind.BACTERIA) {
            color = Color.argb((int) (220 * opacity), 22, 72, 77);
        } else if (selectedTheme == ThemeData.ThemeKind.WATER) {
            color = Color.argb((int) (232 * opacity), 236, 252, 255);
        } else {
            color = Color.argb((int) (212 * opacity), 31, 40, 94);
        }
        paint.setShader(null);
        paint.setColor(color);
        canvas.drawRoundRect(rect, radius, radius, paint);
        stroke.setStrokeWidth(dp(1f));
        if (selectedTheme == ThemeData.ThemeKind.FRUIT) {
            stroke.setColor(Color.argb(55, 86, 72, 49));
        } else if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) {
            stroke.setColor(Color.argb(100, 39, 143, 179));
        } else if (selectedTheme == ThemeData.ThemeKind.FOOD) {
            stroke.setColor(Color.argb(85, 173, 87, 55));
        } else if (selectedTheme == ThemeData.ThemeKind.BACTERIA) {
            stroke.setColor(Color.argb(115, 119, 244, 211));
        } else if (selectedTheme == ThemeData.ThemeKind.WATER) {
            stroke.setColor(Color.argb(100, 43, 151, 202));
        } else {
            stroke.setColor(Color.argb(92, 196, 211, 255));
        }
        canvas.drawRoundRect(rect, radius, radius, stroke);
    }

    private void drawSectionLabel(Canvas canvas, String label, float y) {
        paint.setTextAlign(Paint.Align.LEFT);
        paint.setTypeface(FONT_BOLD);
        paint.setTextSize(dp(12.5f));
        paint.setColor(textPrimary());
        canvas.drawText(label, dp(16f), y, paint);
    }

    private void drawTwoLineText(Canvas canvas, String text, float x, float y, float right, float lineHeight) {
        int mid = text.length() > 9 ? text.length() / 2 : text.length();
        if (mid >= text.length()) {
            canvas.drawText(text, x, y, paint);
        } else {
            canvas.drawText(text.substring(0, mid), x, y, paint);
            canvas.drawText(text.substring(mid), x, y + lineHeight, paint);
        }
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        if (disposed || !running) return true;
        int action = event.getActionMasked();
        if (action == MotionEvent.ACTION_CANCEL) {
            cancelTouchGesture();
            invalidate();
            return true;
        }
        if (action == MotionEvent.ACTION_DOWN) activePointerId = event.getPointerId(0);
        // 主手指离开后忽略剩余手指，直到下一次全新的 DOWN。
        if (activePointerId < 0) return true;
        int pointerIndex = event.findPointerIndex(activePointerId);
        if (action == MotionEvent.ACTION_POINTER_UP
                && event.getPointerId(event.getActionIndex()) == activePointerId) {
            cancelTouchGesture();
            invalidate();
            return true;
        }
        if (pointerIndex < 0) {
            cancelTouchGesture();
            invalidate();
            return true;
        }
        float x = event.getX(pointerIndex);
        float y = event.getY(pointerIndex);
        if (action == MotionEvent.ACTION_UP) activePointerId = -1;

        if (screenState == ScreenState.MENU) {
            if (event.getActionMasked() == MotionEvent.ACTION_UP) {
                if (menuReplayRect.contains(x, y)) {
                    if (startHighestScoreReplay()) vibrate(12); else vibrate(5);
                    return performClick();
                }
                if (aiTitleRect.contains(x, y)) {
                    long now = android.os.SystemClock.uptimeMillis();
                    if (now - aiLastTitleTapTime > 3000L) aiTitleTapCount = 0;
                    aiLastTitleTapTime = now;
                    aiTitleTapCount++;
                    vibrate(5);
                    if (aiTitleTapCount >= 5) {
                        aiTitleTapCount = 0;
                        aiSelectionMode = !aiSelectionMode;
                        vibrate(aiSelectionMode ? 24 : 12);
                        invalidate();
                    }
                    return performClick();
                }
                for (int i = 0; i < themeRects.length; i++) {
                    if (themeRects[i].contains(x, y)) {
                        selectedTheme = THEMES[i];
                        preferences.edit().putInt("selected_theme", i).apply();
                        candyBlessingArmed = false;
                        orbRenderer.clearCache();
                        vibrate(8);
                        invalidate();
                        return performClick();
                    }
                }
                for (int i = 0; i < modeRects.length; i++) {
                    if (modeRects[i].contains(x, y)) {
                        selectedMode = MODES[i];
                        preferences.edit().putInt("selected_mode", i).apply();
                        vibrate(8);
                        invalidate();
                        return performClick();
                    }
                }
                if (mergeSoundRect.contains(x, y)) {
                    mergeSoundEnabled = !mergeSoundEnabled;
                    preferences.edit().putBoolean("sound_merge", mergeSoundEnabled).apply();
                    gameAudio.setSoundEnabled(mergeSoundEnabled, dropSoundEnabled);
                    vibrate(7);
                    invalidate();
                    return performClick();
                }
                if (dropSoundRect.contains(x, y)) {
                    dropSoundEnabled = !dropSoundEnabled;
                    preferences.edit().putBoolean("sound_drop", dropSoundEnabled).apply();
                    gameAudio.setSoundEnabled(mergeSoundEnabled, dropSoundEnabled);
                    vibrate(7);
                    invalidate();
                    return performClick();
                }
                if (effectRect.contains(x, y)) {
                    if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) {
                        tideEnabled = !tideEnabled;
                        preferences.edit().putBoolean("effect_tide", tideEnabled).apply();
                        vibrate(8);
                    } else if (selectedTheme == ThemeData.ThemeKind.PLANET) {
                        wormholeEnabled = !wormholeEnabled;
                        preferences.edit().putBoolean("effect_wormhole", wormholeEnabled).apply();
                        vibrate(8);
                    } else if (selectedTheme == ThemeData.ThemeKind.FOOD) {
                        candyBlessingEnabled = !candyBlessingEnabled;
                        preferences.edit().putBoolean("effect_candy_blessing",
                                candyBlessingEnabled).apply();
                        vibrate(8);
                    } else if (selectedTheme == ThemeData.ThemeKind.BACTERIA) {
                        bacteriaDivisionEnabled = !bacteriaDivisionEnabled;
                        preferences.edit().putBoolean("effect_bacteria_division",
                                bacteriaDivisionEnabled).apply();
                        vibrate(8);
                    } else if (selectedTheme == ThemeData.ThemeKind.WATER) {
                        waterTornadoEnabled = !waterTornadoEnabled;
                        preferences.edit().putBoolean("effect_water_tornado",
                                waterTornadoEnabled).apply();
                        if (waterTornadoEnabled) {
                            resetWaterTornado(42f + random.nextFloat() * 30f);
                        } else {
                            waterTornadoActive = false;
                            waterTornadoAge = 0f;
                            waterTornadoBurstCount = 0;
                        }
                        vibrate(8);
                    }
                    invalidate();
                    return performClick();
                }
                if (startRect.contains(x, y)) {
                    if (aiSelectionMode) startAiGame(); else continueOrStartGame();
                    vibrate(14);
                    return performClick();
                }
            }
            return true;
        }

        if (replayMode) {
            if (action == MotionEvent.ACTION_DOWN && replayProgressRect.contains(x, y)) {
                replayDragging = true;
                replayDragTarget = replayRecord == null ? 0f : clamp(
                        (x - replayProgressRect.left) / Math.max(1f, replayProgressRect.width()),
                        0f, 1f) * replayRecord.duration;
                invalidate();
                return true;
            }
            if (action == MotionEvent.ACTION_MOVE && replayDragging) {
                replayDragTarget = replayRecord == null ? 0f : clamp(
                        (x - replayProgressRect.left) / Math.max(1f, replayProgressRect.width()),
                        0f, 1f) * replayRecord.duration;
                invalidate();
                return true;
            }
            if ((action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL)
                    && replayDragging) {
                replayDragging = false;
                if (action == MotionEvent.ACTION_UP) {
                    requestReplaySeek(replayDragTarget);
                    performClick();
                } else invalidate();
                return true;
            }
            if (action == MotionEvent.ACTION_UP) {
                if (backRect.contains(x, y)) {
                    stopReplayAndRestoreSettings();
                    cancelAiPlanning();
            screenState = ScreenState.MENU;
                    invalidate();
                    return performClick();
                }
                if (replayPauseRect.contains(x, y) && !replaySeeking) {
                    if (replayClock >= replayRecord.duration - 0.0001f) {
                        requestReplaySeek(0f);
                        replayPaused = false;
                    } else {
                        replayPaused = !replayPaused;
                    }
                    lastFrameNanos = System.nanoTime();
                    invalidate();
                    return performClick();
                }
            }
            return true;
        }

        if (restartConfirmVisible) {
            if (event.getActionMasked() == MotionEvent.ACTION_UP) {
                if (confirmYesRect.contains(x, y)) {
                    if (aiMode) startAiGame(); else startNewGame();
                    vibrate(16);
                    return performClick();
                }
                if (confirmNoRect.contains(x, y)) {
                    restartConfirmVisible = false;
                    lastFrameNanos = System.nanoTime();
                    invalidate();
                    return performClick();
                }
            }
            return true;
        }

        if (world.isGameOver()) {
            if (event.getActionMasked() == MotionEvent.ACTION_UP) {
                if (overlayRestartRect.contains(x, y)) {
                    if (aiMode) startAiGame(); else startNewGame();
                    return performClick();
                }
                if (overlayMenuRect.contains(x, y)) {
                    aiMode = false;
                    setKeepScreenOn(false);
                    cancelAiPlanning();
            screenState = ScreenState.MENU;
                    invalidate();
                    return performClick();
                }
            }
            return true;
        }

        if (event.getActionMasked() == MotionEvent.ACTION_UP) {
            if (backRect.contains(x, y)) {
                if (!aiMode) {
                    saveActiveGame();
                    saveBest(Math.max(currentBest, world.score()));
                    saveCurrentBestReplay();
                }
                aiMode = false;
                setKeepScreenOn(false);
                cancelAiPlanning();
            screenState = ScreenState.MENU;
                restartConfirmVisible = false;
                aiming = false;
                invalidate();
                return performClick();
            }
            if (guideRect.contains(x, y)) {
                aiming = false;
                guideEnabled = !guideEnabled;
                vibrate(8);
                invalidate();
                return performClick();
            }
            if (restartRect.contains(x, y)) {
                restartConfirmVisible = true;
                aiming = false;
                invalidate();
                return performClick();
            }
            if (!aiMode && selectedTheme == ThemeData.ThemeKind.FOOD
                    && blessingRect.contains(x, y)) {
                if (candyBlessingCount > 0) {
                    candyBlessingArmed = !candyBlessingArmed;
                    vibrate(candyBlessingArmed ? 14 : 7);
                } else {
                    candyBlessingArmed = false;
                    vibrate(5);
                }
                aiming = false;
                invalidate();
                return performClick();
            }
        }

        if (aiMode) return true;

        if (selectedTheme == ThemeData.ThemeKind.FOOD && candyBlessingArmed) {
            if (event.getActionMasked() == MotionEvent.ACTION_UP) {
                int removedLevel = world.removeBodyAt(x, y);
                if (removedLevel >= 0) {
                    recordRunEvent(REPLAY_EVENT_REMOVE, removedLevel, x, y);
                    candyBlessingCount = Math.max(0, candyBlessingCount - 1);
                    candyBlessingArmed = false;
                    scorePopups.add(new ScorePopup(x, y - dp(10f),
                            "糖果祝福", 1.05f, true));
                    gameAudio.playBlessingUse();
                    vibrate(22);
                    saveActiveGame();
                } else {
                    vibrate(5);
                }
                performClick();
                invalidate();
            }
            return true;
        }

        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                if (readyToDrop && y >= worldTop - dp(8f)) {
                    aiming = true;
                    updateHeldX(x);
                }
                break;
            case MotionEvent.ACTION_MOVE:
                if (aiming && readyToDrop) updateHeldX(x);
                break;
            case MotionEvent.ACTION_UP:
                if (aiming && readyToDrop) {
                    updateHeldX(x);
                    dropCurrent();
                    performClick();
                }
                aiming = false;
                break;
            case MotionEvent.ACTION_CANCEL:
                aiming = false;
                break;
            default:
                break;
        }
        return true;
    }

    private void updateHeldX(float x) {
        float radius = world.radiusFor(currentLevel);
        heldX = clamp(x, worldLeft + radius, worldRight - radius);
    }

    @Override
    public boolean performClick() {
        super.performClick();
        return true;
    }

    boolean handleBackPressed() {
        if (restartConfirmVisible) {
            restartConfirmVisible = false;
            lastFrameNanos = System.nanoTime();
            invalidate();
            return true;
        }
        if (screenState == ScreenState.GAME) {
            if (replayMode) {
                stopReplayAndRestoreSettings();
                cancelAiPlanning();
            screenState = ScreenState.MENU;
                invalidate();
                return true;
            }
            if (!aiMode) {
                saveActiveGame();
                saveBest(Math.max(currentBest, world.score()));
                saveCurrentBestReplay();
            }
            aiMode = false;
            setKeepScreenOn(false);
            cancelAiPlanning();
            screenState = ScreenState.MENU;
            aiming = false;
            invalidate();
            return true;
        }
        return false;
    }

    private void cancelTouchGesture() {
        aiming = false;
        activePointerId = -1;
        replayDragging = false;
    }

    void pauseLoop() {
        cancelTouchGesture();
        cancelAiPlanning();
        gameAudio.pause();
        if (!aiMode && !replayMode) {
            saveActiveGame();
            saveCurrentBestReplay();
        }
        running = false;
        lastFrameNanos = 0L;
    }

    void resumeLoop() {
        if (disposed) return;
        gameAudio.resume();
        running = true;
        lastFrameNanos = 0L;
        invalidate();
    }

    void dispose() {
        if (disposed) return;
        disposed = true;
        setKeepScreenOn(false);
        running = false;
        cancelAiPlanning();
        aiExecutor.shutdownNow();
        clearBackgroundCache();
        orbRenderer.clearCache();
        gameAudio.release();
    }

    @Override
    protected void onDetachedFromWindow() {
        setKeepScreenOn(false);
        if (!aiMode && !replayMode) saveActiveGame();
        cancelAiPlanning();
        running = false;
        clearBackgroundCache();
        orbRenderer.clearCache();
        cancelTouchGesture();
        lastFrameNanos = 0L;
        gameAudio.pause();
        // View 可能只是因窗口切换而暂时脱离；此时释放 SoundPool 会造成重新挂载后永久无声。
        // 真正的资源释放统一交给 Activity.onDestroy()。
        super.onDetachedFromWindow();
    }

    @Override
    protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        if (!disposed && getContext() instanceof MainActivity
                && ((MainActivity) getContext()).isGameResumed()) resumeLoop();
    }

    void trimMemory() {
        clearBackgroundCache();
        orbRenderer.clearCache();
        cachedReplayJson = null;
        cachedReplayRecord = null;
    }

    private int effectFlags() {
        return (tideEnabled ? 1 : 0) | (wormholeEnabled ? 2 : 0)
                | (candyBlessingEnabled ? 4 : 0) | (bacteriaDivisionEnabled ? 8 : 0)
                | (waterTornadoEnabled ? 16 : 0);
    }

    private void applyEffectFlags(int flags) {
        tideEnabled = (flags & 1) != 0;
        wormholeEnabled = (flags & 2) != 0;
        candyBlessingEnabled = (flags & 4) != 0;
        bacteriaDivisionEnabled = (flags & 8) != 0;
        waterTornadoEnabled = (flags & 16) != 0;
        world.setBacteriaDivisionEnabled(bacteriaDivisionEnabled);
    }

    private int savedEffectFlags(String prefix) {
        return (preferences.getBoolean(prefix + "_run_tide", tideEnabled) ? 1 : 0)
                | (preferences.getBoolean(prefix + "_run_wormhole", wormholeEnabled) ? 2 : 0)
                | (preferences.getBoolean(prefix + "_run_candy", candyBlessingEnabled) ? 4 : 0)
                | (preferences.getBoolean(prefix + "_run_bacteria", bacteriaDivisionEnabled) ? 8 : 0)
                | (preferences.getBoolean(prefix + "_run_tornado", waterTornadoEnabled) ? 16 : 0);
    }

    private boolean hasActiveSave(ThemeData.ThemeKind theme, ThemeData.GameMode mode) {
        String prefix = savePrefix(theme, mode);
        return preferences.getBoolean(prefix + "_valid", false)
                && !preferences.getString(prefix + "_world", "").isEmpty();
    }

    private String encodeAmbientFish() {
        if (ambientFish == null) return "";
        try {
            JSONArray a = new JSONArray();
            a.put(ambientFish.x).put(ambientFish.y).put(ambientFish.speed).put(ambientFish.size)
                    .put(ambientFish.phase).put(ambientFish.life).put(ambientFish.maxLife)
                    .put(ambientFish.direction).put(ambientFish.color);
            return a.toString();
        } catch (JSONException ignored) { return ""; }
    }

    private void restoreAmbientFish(String data) {
        ambientFish = null;
        if (data.isEmpty()) return;
        try {
            JSONArray a = new JSONArray(data);
            if (a.length() != 9) return;
            AmbientFish fish = new AmbientFish();
            fish.x = (float) a.optDouble(0, 0);
            fish.y = (float) a.optDouble(1, 0);
            fish.speed = (float) a.optDouble(2, 0);
            fish.size = (float) a.optDouble(3, 1);
            fish.phase = (float) a.optDouble(4, 0);
            fish.life = (float) a.optDouble(5, 0);
            fish.maxLife = (float) a.optDouble(6, 1);
            fish.direction = a.optInt(7, 1);
            fish.color = a.optInt(8, 0);
            if (fish.life > 0) ambientFish = fish;
        } catch (JSONException ignored) { }
    }

    private void saveActiveGame() {
        if (aiMode || replayMode || screenState != ScreenState.GAME || world.isGameOver()
                || worldRight <= worldLeft || worldBottom <= worldTop) {
            return;
        }
        String worldState = world.exportState();
        if (worldState == null) return;
        String prefix = savePrefix(selectedTheme, selectedMode);
        float heldNormalized = clamp((heldX - worldLeft)
                / Math.max(1f, worldRight - worldLeft), 0f, 1f);
        preferences.edit()
                .putBoolean(prefix + "_valid", true)
                .putString(prefix + "_world", worldState)
                .putInt(prefix + "_current", currentLevel)
                .putInt(prefix + "_next", nextLevel)
                .putBoolean(prefix + "_ready", readyToDrop)
                .putFloat(prefix + "_delay", Math.max(0f, nextReadyDelay))
                .putFloat(prefix + "_held", heldNormalized)
                .putFloat(prefix + "_tide_clock", tideClock)
                .putFloat(prefix + "_wormhole_countdown", wormholeCountdown)
                .putFloat(prefix + "_water_tornado_countdown", waterTornadoCountdown)
                .putFloat(prefix + "_fish_countdown", fishCountdown)
                .putInt(prefix + "_candy_blessings", Math.max(0, candyBlessingCount))
                .putFloat(prefix + "_visual_clock", visualClock)
                .putLong(prefix + "_effect_random", random.savedState())
                .putString(prefix + "_ambient_fish", encodeAmbientFish())
                .putBoolean(prefix + "_tornado_active", waterTornadoActive)
                .putFloat(prefix + "_tornado_age", waterTornadoAge)
                .putFloat(prefix + "_tornado_x", (waterTornadoX - worldLeft) / Math.max(1f, worldRight - worldLeft))
                .putInt(prefix + "_tornado_direction", waterTornadoDirection)
                .putInt(prefix + "_tornado_bursts", waterTornadoBurstCount)
                .putInt(prefix + "_run_version", runReplayVersion)
                .putInt(prefix + "_run_initial_effects", runInitialEffectFlags)
                .putBoolean(prefix + "_run_tide", tideEnabled)
                .putBoolean(prefix + "_run_wormhole", wormholeEnabled)
                .putBoolean(prefix + "_run_candy", candyBlessingEnabled)
                .putBoolean(prefix + "_run_bacteria", bacteriaDivisionEnabled)
                .putBoolean(prefix + "_run_tornado", waterTornadoEnabled)
                .putLong(prefix + "_run_seed", runSeed)
                .putFloat(prefix + "_run_elapsed", Math.max(0f, runElapsed))
                .putBoolean(prefix + "_run_recordable", runReplayRecordable)
                .putString(prefix + "_run_events", encodeRunEvents())
                .apply();
    }

    private boolean restoreActiveGame() {
        stopReplayAndRestoreSettings();
        cancelAiPlanning();
        aiMode = false;
        setKeepScreenOn(false);
        String prefix = savePrefix(selectedTheme, selectedMode);
        if (!hasActiveSave(selectedTheme, selectedMode)) return false;

        world.setTheme(selectedTheme);
        world.setBacteriaDivisionEnabled(bacteriaDivisionEnabled);
        world.setWarningLine(warningLine);
        calculateWorldBounds();
        String encoded = preferences.getString(prefix + "_world", "");
        if (!world.importState(encoded)) {
            clearActiveSave(selectedTheme, selectedMode);
            return false;
        }

        scorePopups.clear();
        waterMergeEffects.clear();
        clearJellyOrientationState();
        screenState = ScreenState.GAME;
        restartConfirmVisible = false;
        currentLevel = Math.max(0, Math.min(ThemeData.MAX_SPAWN_LEVEL,
                preferences.getInt(prefix + "_current", 0)));
        nextLevel = Math.max(0, Math.min(ThemeData.MAX_SPAWN_LEVEL,
                preferences.getInt(prefix + "_next", 0)));
        readyToDrop = preferences.getBoolean(prefix + "_ready", true);
        candyBlessingCount = selectedTheme == ThemeData.ThemeKind.FOOD
                ? Math.max(0, preferences.getInt(prefix + "_candy_blessings", 0)) : 0;
        candyBlessingArmed = false;
        nextReadyDelay = Math.max(0f, preferences.getFloat(prefix + "_delay", 0f));
        float heldNormalized = clamp(preferences.getFloat(prefix + "_held", 0.5f), 0f, 1f);
        float radius = world.radiusFor(currentLevel);
        heldX = clamp(worldLeft + heldNormalized * (worldRight - worldLeft),
                worldLeft + radius, worldRight - radius);
        tideClock = Math.max(0f, preferences.getFloat(prefix + "_tide_clock", 0f));
        wormholeCountdown = Math.max(0f,
                preferences.getFloat(prefix + "_wormhole_countdown",
                        28f + random.nextFloat() * 12f));
        resetWaterTornado(Math.max(8f,
                preferences.getFloat(prefix + "_water_tornado_countdown",
                        50f + random.nextFloat() * 30f)));
        fishCountdown = Math.max(0f,
                preferences.getFloat(prefix + "_fish_countdown",
                        15f + random.nextFloat() * 18f));
        autosaveCountdown = 3.0f;
        ambientFish = null;
        bestSaved = false;
        aiming = false;
        currentBest = loadBest(selectedTheme, selectedMode);
        runSeed = preferences.getLong(prefix + "_run_seed", 0L);
        runElapsed = Math.max(0f, preferences.getFloat(prefix + "_run_elapsed", 0f));
        runReplayRecordable = preferences.getBoolean(prefix + "_run_recordable", false)
                && runSeed != 0L;
        decodeRunEvents(preferences.getString(prefix + "_run_events", ""));
        runReplayVersion = preferences.getInt(prefix + "_run_version", 1);
        runInitialEffectFlags = preferences.getInt(prefix + "_run_initial_effects",
                savedEffectFlags(prefix));
        visualClock = Math.max(0f, preferences.getFloat(prefix + "_visual_clock", 0f));
        liveAccumulator = 0f;
        if (preferences.contains(prefix + "_effect_random")) {
            random.restoreState(preferences.getLong(prefix + "_effect_random", 0L));
            restoreAmbientFish(preferences.getString(prefix + "_ambient_fish", ""));
            waterTornadoCountdown = preferences.getFloat(prefix + "_water_tornado_countdown", 60f);
            waterTornadoActive = preferences.getBoolean(prefix + "_tornado_active", false);
            waterTornadoAge = preferences.getFloat(prefix + "_tornado_age", 0f);
            waterTornadoX = worldLeft + preferences.getFloat(prefix + "_tornado_x", 0.5f)
                    * (worldRight - worldLeft);
            waterTornadoDirection = preferences.getInt(prefix + "_tornado_direction", 1);
            waterTornadoBurstCount = Math.max(0, Math.min(3,
                    preferences.getInt(prefix + "_tornado_bursts", 0)));
        }
        // 菜单允许中途更改规则；记录切换时刻，不能把整段历史按最终开关重演。
        if (runReplayRecordable && savedEffectFlags(prefix) != effectFlags()) {
            recordRunEvent(REPLAY_EVENT_SETTINGS, effectFlags(), worldLeft, worldTop);
            if (runReplayVersion >= 2) runReplayVersion = 3;
        }
        if (!runReplayRecordable) runReplayEvents.clear();
        lastFrameNanos = System.nanoTime();
        invalidate();
        return true;
    }

    private void clearActiveSave(ThemeData.ThemeKind theme, ThemeData.GameMode mode) {
        String prefix = savePrefix(theme, mode);
        preferences.edit()
                .putBoolean(prefix + "_valid", false)
                .remove(prefix + "_world")
                .remove(prefix + "_current")
                .remove(prefix + "_next")
                .remove(prefix + "_ready")
                .remove(prefix + "_delay")
                .remove(prefix + "_held")
                .remove(prefix + "_tide_clock")
                .remove(prefix + "_wormhole_countdown")
                .remove(prefix + "_water_tornado_countdown")
                .remove(prefix + "_fish_countdown")
                .remove(prefix + "_candy_blessings")
                .remove(prefix + "_run_seed")
                .remove(prefix + "_run_elapsed")
                .remove(prefix + "_run_recordable")
                .remove(prefix + "_run_events")
                .remove(prefix + "_visual_clock")
                .remove(prefix + "_effect_random")
                .remove(prefix + "_ambient_fish")
                .remove(prefix + "_tornado_active")
                .remove(prefix + "_tornado_age")
                .remove(prefix + "_tornado_x")
                .remove(prefix + "_tornado_direction")
                .remove(prefix + "_tornado_bursts")
                .remove(prefix + "_run_version")
                .remove(prefix + "_run_initial_effects")
                .remove(prefix + "_run_tide")
                .remove(prefix + "_run_wormhole")
                .remove(prefix + "_run_candy")
                .remove(prefix + "_run_bacteria")
                .remove(prefix + "_run_tornado")
                .apply();
    }

    private static String savePrefix(ThemeData.ThemeKind theme, ThemeData.GameMode mode) {
        return "active_" + theme.name() + "_" + mode.name();
    }

    private int loadBest(ThemeData.ThemeKind theme, ThemeData.GameMode mode) {
        return preferences.getInt(bestKey(theme, mode), 0);
    }

    private void saveBest(int score) {
        if (aiMode || score <= loadBest(selectedTheme, selectedMode)) return;
        preferences.edit().putInt(bestKey(selectedTheme, selectedMode), score).apply();
        currentBest = score;
    }

    private static String bestKey(ThemeData.ThemeKind theme, ThemeData.GameMode mode) {
        return "best_" + theme.name() + "_" + mode.name();
    }

    private void playMergeFeedback(int level) {
        vibrate(Math.min(30, 10 + level * 2));
        gameAudio.playMerge(level, selectedTheme);
    }

    private void playGameOverFeedback() {
        vibrate(90);
        gameAudio.playGameOver();
    }

    private void vibrate(long millis) {
        if (vibrator == null || !vibrator.hasVibrator()) return;
        try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                vibrator.vibrate(VibrationEffect.createOneShot(millis, VibrationEffect.DEFAULT_AMPLITUDE));
            } else {
                //noinspection deprecation
                vibrator.vibrate(millis);
            }
        } catch (SecurityException ignored) {
        }
    }

    private int textPrimary() {
        if (selectedTheme == ThemeData.ThemeKind.FRUIT) return Color.rgb(64, 56, 47);
        if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) return Color.rgb(20, 63, 82);
        if (selectedTheme == ThemeData.ThemeKind.FOOD) return Color.rgb(83, 49, 39);
        if (selectedTheme == ThemeData.ThemeKind.BACTERIA) return Color.rgb(235, 255, 248);
        if (selectedTheme == ThemeData.ThemeKind.WATER) return Color.rgb(22, 72, 94);
        return Color.rgb(244, 247, 255);
    }

    private int textSecondary() {
        if (selectedTheme == ThemeData.ThemeKind.FRUIT) return Color.rgb(121, 105, 88);
        if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) return Color.rgb(55, 103, 122);
        if (selectedTheme == ThemeData.ThemeKind.FOOD) return Color.rgb(137, 91, 72);
        if (selectedTheme == ThemeData.ThemeKind.BACTERIA) return Color.rgb(157, 220, 208);
        if (selectedTheme == ThemeData.ThemeKind.WATER) return Color.rgb(55, 119, 145);
        return Color.rgb(190, 204, 235);
    }

    private int accentColor() {
        switch (selectedTheme) {
            case JELLYFISH:
                return Color.rgb(26, 158, 197);
            case PLANET:
                return Color.rgb(173, 188, 255);
            case FOOD:
                return Color.rgb(229, 90, 102);
            case BACTERIA:
                return Color.rgb(102, 240, 201);
            case WATER:
                return Color.rgb(24, 156, 211);
            case FRUIT:
            default:
                return Color.rgb(226, 111, 57);
        }
    }

    private int gameContainerColor() {
        switch (selectedTheme) {
            case JELLYFISH:
                return Color.rgb(151, 211, 227);
            case PLANET:
                return Color.rgb(60, 71, 138);
            case FOOD:
                return Color.rgb(250, 213, 181);
            case BACTERIA:
                return Color.rgb(39, 115, 112);
            case WATER:
                return Color.rgb(142, 218, 239);
            case FRUIT:
            default:
                return Color.rgb(248, 235, 214);
        }
    }

    private int containerBorder() {
        if (selectedTheme == ThemeData.ThemeKind.FRUIT) return Color.argb(95, 94, 70, 46);
        if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) return Color.argb(150, 218, 250, 255);
        if (selectedTheme == ThemeData.ThemeKind.FOOD) return Color.argb(125, 179, 83, 55);
        if (selectedTheme == ThemeData.ThemeKind.BACTERIA) return Color.argb(150, 126, 255, 216);
        if (selectedTheme == ThemeData.ThemeKind.WATER) return Color.argb(145, 225, 252, 255);
        return Color.argb(132, 173, 209, 255);
    }

    private int containerLine() {
        if (selectedTheme == ThemeData.ThemeKind.FRUIT) return Color.rgb(171, 104, 66);
        if (selectedTheme == ThemeData.ThemeKind.JELLYFISH) return Color.rgb(220, 250, 255);
        if (selectedTheme == ThemeData.ThemeKind.FOOD) return Color.rgb(221, 92, 87);
        if (selectedTheme == ThemeData.ThemeKind.BACTERIA) return Color.rgb(161, 255, 220);
        if (selectedTheme == ThemeData.ThemeKind.WATER) return Color.rgb(224, 251, 255);
        return Color.rgb(169, 213, 255);
    }

    private boolean usesLightPanels() {
        return selectedTheme == ThemeData.ThemeKind.FRUIT
                || selectedTheme == ThemeData.ThemeKind.JELLYFISH
                || selectedTheme == ThemeData.ThemeKind.FOOD
                || selectedTheme == ThemeData.ThemeKind.WATER;
    }

    private static RectF[] makeRects(int count) {
        RectF[] rects = new RectF[Math.max(0, count)];
        for (int i = 0; i < rects.length; i++) rects[i] = new RectF();
        return rects;
    }

    private float dp(float value) {
        return value * density;
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }

    private static int withAlpha(int color, int alpha) {
        return Color.argb(Math.max(0, Math.min(255, alpha)),
                Color.red(color), Color.green(color), Color.blue(color));
    }

    private static int blend(int a, int b, float t) {
        float u = Math.max(0f, Math.min(1f, t));
        return Color.rgb(
                (int) (Color.red(a) * (1f - u) + Color.red(b) * u),
                (int) (Color.green(a) * (1f - u) + Color.green(b) * u),
                (int) (Color.blue(a) * (1f - u) + Color.blue(b) * u));
    }
}
''',

}

def fallback_icon(target):
    width = height = 512
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            dx = x - 256.0
            dy = y - 256.0
            distance = math.hypot(dx, dy)
            if distance <= 226.0:
                t = min(1.0, distance / 226.0)
                red = int(52 * (1.0 - t) + 91 * t)
                green = int(203 * (1.0 - t) + 102 * t)
                blue = int(241 * (1.0 - t) + 225 * t)
                alpha = 255
                # 两个高光让后备图标仍然像一枚水泡。
                if ((x - 187) / 58.0) ** 2 + ((y - 171) / 82.0) ** 2 < 1.0:
                    red, green, blue = 232, 252, 255
                if ((x - 342) / 22.0) ** 2 + ((y - 337) / 22.0) ** 2 < 1.0:
                    red, green, blue = 183, 206, 255
            else:
                red = green = blue = alpha = 0
            raw.extend((red, green, blue, alpha))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (struct.pack('>I', len(data)) + kind + data
                + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff))

    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(bytes(raw), 9))
           + chunk(b'IEND', b''))
    target.write_bytes(png)

def prepare_icon():
    target = PROJECT / 'app/src/main/res/drawable-nodpi/game_icon.png'
    target.parent.mkdir(parents=True, exist_ok=True)
    preferred = [ROOT / name for name in
                 ('万象合成.png', '万象合成(1).png', 'game_icon.png', 'icon.png')]
    candidates = preferred + sorted(ROOT.glob('*.png')) + sorted(ROOT.glob('*/*.png'))
    for candidate in candidates:
        if candidate.is_file() and PROJECT not in candidate.parents:
            with candidate.open('rb') as icon:
                signature = icon.read(24)
            if (len(signature) == 24 and signature[:8] == b'\x89PNG\r\n\x1a\n'
                    and signature[12:16] == b'IHDR'
                    and all(struct.unpack('>II', signature[16:24]))):
                shutil.copyfile(candidate, target)
                print(f'Using repository icon: {candidate.name}')
                return
    fallback_icon(target)
    print('No repository PNG found; generated fallback icon.')

def prepare_audio():
    project = PROJECT
    source = (project / 'app/src/main/java/com/qili/wondermerge/GameAudio.java').read_text(encoding='utf-8')
    samples = re.findall(r'load\(pool, context, "([^"]+)"\s*,\s*GameAudio::(\w+)\)', source)
    if len(samples) != 12:
        raise RuntimeError(f'Expected 12 sound definitions, got {len(samples)}')
    output = project / 'app/src/main/assets/sounds'
    output.mkdir(parents=True, exist_ok=True)
    # 从同一份源码提取合成算法，避免手机播放的波形与开发版本不一致。
    methods = source[source.index('    private static void writeWave'):]
    imports = 'import java.io.*;\nimport java.nio.*;\nimport java.nio.charset.StandardCharsets;\n'
    main = 'public static void main(String[] args) throws Exception {\n'
    for name, method in samples:
        main += f'writeWave(new File(args[0], "{name}"), {method}());\n'
    main += '}\n'
    program = imports + 'class SoundAssets {\nprivate static final int SAMPLE_RATE = 44_100;\n' + main + methods
    with tempfile.TemporaryDirectory(prefix='wondermerge-audio-') as directory:
        generator = Path(directory) / 'SoundAssets.java'
        generator.write_text(program, encoding='utf-8')
        subprocess.run(['java', '--source', '17', str(generator), str(output.resolve())], check=True)
    for name, _ in samples:
        with wave.open(str(output / name), 'rb') as audio:
            assert audio.getnchannels() == 1 and audio.getsampwidth() == 2
            assert audio.getframerate() == 44100 and audio.getnframes() > 0
    print(f'Prepared {len(samples)} original PCM sounds.')

def main():
    # 只重建这个脚本专用的输出目录，不改动仓库中的其他文件。
    if PROJECT.is_symlink():
        raise RuntimeError('generated_project must not be a symbolic link')
    if PROJECT.exists():
        shutil.rmtree(PROJECT)
    for name, content in SOURCES.items():
        target = PROJECT / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding='utf-8')
    prepare_icon()
    prepare_audio()
    print(f'Generated {len(SOURCES)} source files, icon and 12 PCM sounds: {PROJECT}')


if __name__ == '__main__':
    main()
