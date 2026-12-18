# Copyright (C) 2026 cheer
# SPDX-License-Identifier: AGPL-3.0-only
"""Original teaching material, not observations. All lengths are in metres."""

TITLE = '冰川真的变薄了吗？'
ENGLISH = 'When a shift looks like ice loss'
INTRO = '两次测量之间，冰面明明没有变化。为什么把两张高程图相减，却会得到一条“消融带”？'

# Chinese heading, English heading, map label, sentences.
# Each sentence: English, Chinese, sidebar title, scientific explanation, syntax, related concepts.
SECTIONS = [
    ('同一坐标，不同地点', 'Same coordinates, different ground', '观测', [
        ('A glacier can appear to thin even when its surface has not changed.',
         '即使冰川表面没有变化，测量结果也可能显示冰面变薄。',
         '实际相减的是哪两个高度？',
         '数字高程模型（DEM）给每个网格位置记录一个高程。如果第二幅图取到了偏下坡的位置，两次相减就会得到负值。这个差值来自坡面原有的起伏，而不是冰的流失。',
         '主干是 **A glacier can appear to thin**。*can* 表示可能，*appear to* 区分表观变化与真实变化。**even when** 引出让步条件：地表未变，观测仍可能显示减薄。', ['dem','registration']),
        ('What looks like a change through time may instead be a difference between two nearby points on a slope.',
         '看似随时间发生的变化，实际可能是坡面上两个相邻地点本来就存在的高差。',
         '时间差为何混入了空间差？',
         r'把水平坐标记作 $x$，两期的真实高程分别记作 $h_1$ 和 $h_2$。我们关心的是同一位置的 $h_2(x)-h_1(x)$，但实际拿到的第二期高程可能是 $h_2(x+d)$。若这一段坡面没有变化，剩下的便是空间上的高差。',
         '**What looks like a change through time** 是整个句子的主语。*instead* 把解释从“同一点的时间差”转向“同一时刻的空间差”。', ['dem','difference']),
    ]),
    ('从水平错位到高差', 'From displacement to bias', '机制', [
        ('Let $d$ denote the signed horizontal sampling offset along a profile whose positive direction is uphill.',
         '沿一条以上坡为正向的剖面，用 $d$ 表示带正负号的水平采样偏移。',
         '先规定正方向',
         r'$d$ 量的是水平投影长度，不是沿坡面走过的距离。这里把实际取样位置减去预定位置：正数表示取到更高处，负数表示取到更低处。用于改正采样位置的位移方向则相反。',
         '**Let … denote …** 是给符号下定义的常见结构。*whose positive direction is uphill* 修饰 *a profile*，而不是 *offset*。', ['slope','registration']),
        (r'On a plane inclined at angle $\alpha$, the apparent elevation change is $e = d\tan\alpha$.',
         r'在坡角为 $\alpha$ 的平面上，这一错位造成的表观高程变化为 $e = d\tan\alpha$。',
         '从剖面读出斜率',
         r'在恒定坡度的剖面上，每水平前进一米，高程就增加 $\tan\alpha$ 米。因此水平移动 $d$ 米带来的高差为 $d\tan\alpha$。这是平面上的精确关系；对弯曲地表，它只是在足够短的距离内成立的一阶近似。',
         '**On a plane inclined at angle …** 限定适用条件，*inclined* 是过去分词，修饰 *plane*。主句中 *apparent* 特指观测到的表观变化。', ['slope','linear']),
        (r'For example, sampling 4 m downhill on a $30^\circ$ slope produces a spurious loss of about 2.31 m in elevation.',
         r'例如，在 $30^\circ$ 的斜坡上沿水平方向向下坡错移4米，测得的高程会虚假降低约2.31米。',
         '负号来自错位方向',
         r'代入 $d=-4\,\mathrm{m}$ 和 $\alpha=30^\circ$，得到 $e=-4/\sqrt{3}\approx-2.31\,\mathrm{m}$。把偏移改为正4米，结果大小不变，符号反转。把坡角调到零，即使存在水平错位，模型的高差也归零。',
         '**sampling …** 是动名词短语，整体作主语，谓语用单数 *produces*。*spurious* 强调这一降低不代表真实的冰损失。', ['slope','difference']),
    ]),
    ('为什么坡向很重要', 'The direction of the shift', '推广', [
        ('Only the component of a horizontal shift perpendicular to the contour contributes to the first-order height error.',
         '水平位移中，只有垂直于等高线的分量才会造成一阶高程误差。',
         '同样的位移，影响可以为零',
         r'等高线的切向是局部高程不变的方向。当地表可微且坡度非零时，最陡上坡方向与等高线垂直。若水平位移长度为 $s$，与最陡上坡方向的夹角为 $\theta$，则 $d=s\cos\theta$。沿等高线偏移时，一阶项为零，但曲率仍可能产生高阶误差。',
         '**Only** 限定主语 *the component*，不是整个 *horizontal shift*。*perpendicular to the contour* 说明哪一个分量起作用。', ['aspect','linear']),
        (r'The same map offset can therefore make one side of a valley appear higher and the other lower.',
         '因此，同一幅图的整体错位可能让谷地一侧显得更高，另一侧显得更低。',
         '看空间图案，而不只看平均值',
         r'假设整幅图向东偏移。沿东向上升的坡面上，取样点偏高；沿东向下降的坡面上，取样点偏低。两侧误差即便恰好相抵，局地的高程变化图仍然是错的。',
         '**make + 宾语 + 动词原形** 表示使某物出现某种状态。*the other lower* 省略重复的 *make … appear*，两侧构成对照。', ['aspect','difference']),
    ]),
    ('如何核对真实变化', 'Testing the explanation', '检验', [
        ('Before interpreting differences over the glacier, estimate the displacement on nearby terrain that is unlikely to have changed.',
         '在解释冰川上的高程差之前，先在附近不太可能发生变化的地形上估计错位。',
         '为什么不直接拿冰面去配准？',
         '冰面高程可能确实发生了变化。如果把这种变化也当作错位去拟合，校正过程本身就可能消除真正的信号。应优先挑选稳定、无积雪且具有不同坡向的地表，剔除滑坡、侵蚀等发生变化的区域。',
         '**Before interpreting …** 给出先后次序，主句是祈使句 *estimate …*。*that is unlikely to have changed* 限定可用于估计的地形。', ['stable','registration']),
        ('Check the correction on separate stable ground; a small residual there does not rule out errors specific to snow or ice.',
         '用另一片稳定地表检验校正效果；即使那里的残差很小，也不能排除雪冰表面特有的误差。',
         '配准通过后，还缺哪一步？',
         '在没有参与拟合的稳定区，检查残差是否仍随坡向或坡度系统变化。检验通过表明几何错位的影响有所减弱，但雪深、雷达穿透和采集季节仍可能改变观测表面。高程变化也不能不经面积积分和密度假设就解释为质量变化。',
         '分号连接两项可独立成句的判断。*there* 指独立稳定区；*does not rule out* 表示“不能排除”，而非“已经证实”。', ['stable','difference']),
    ]),
]

TERMS = {
    'dem': ['数字高程模型','Digital elevation model · DEM',
            '把地表高程表示成空间坐标的函数或采样值集合。这里用规则网格表示，每个像元都对应一个高程值及其空间位置。',
            '从网格坐标与垂直基准出发。裸地地形模型（DTM）和包含表面物体的表面模型（DSM）所描述的表面不同，不能仅凭像元大小判断它们是否可比。','registration'],
    'registration': ['相对配准','Co-registration',
                     '估计并校正两组数据中对应地物的空间偏差，使同一个坐标尽量代表同一个实体位置。',
                     '平移模型只改位置；刚体变换还考虑旋转。自由度越高，越需要空间分布良好的稳定控制区域，否则可能误消真实变化。','stable'],
    'difference': ['高程差分','Elevation differencing',
                   r'在相同水平位置和垂直基准下，计算后一时期与前一时期的高程差 $\Delta h=h_2-h_1$。正值代表升高，负值代表降低。',
                   '总高程差以米计；除以观测间隔可得到年均变化率。面积积分给出体积变化，换算质量还需要密度信息。','dem'],
    'slope': ['坡角','Slope angle',
              r'沿局部最陡方向，地表与水平面的夹角为 $\alpha$。以弧度或角度表示时，须在三角函数中采用相符的单位。',
              r'梯度模长 $\lVert\nabla h\rVert=\tan\alpha$ 是无量纲比值。坡度若写为百分数，则是这个比值乘以100%，不是角度值。','aspect'],
    'linear': ['局部线性化','Local linearization',
               r'用一点处切平面的变化近似真实地表在该点附近的变化。位移很小时，首项为 $\nabla h\cdot\Delta\mathbf{x}$。',
               '平面无需近似；曲率显著时可引入二阶项。冰崖等不连续表面附近，直接使用局部切平面可能失效。','slope'],
    'aspect': ['坡向与投影','Aspect and projection',
               '地形学中的坡向通常指最陡下坡方向。本文为便于说明，明确使用相反的最陡上坡方向作为正向。',
               '空间位移可以分解为沿等高线和垂直等高线的分量。改用下坡为正的约定时，高差关系中的符号也要相应调整。','slope'],
    'stable': ['稳定地表','Stable terrain',
               '在观测时段内，可将真实地形变化视为小于待估几何误差的地表。它充当两期数据之间的共同参照。',
               '用于估计的控制区和用于检验的独立区域应分开。裸岩是候选而非保证：落石和积雪都可能破坏稳定性假设。','registration'],
}

STEPS = [
    (r'e=h(x+d)-h(x)', '同一段地形保持不变。预定位置是 x，第二期实际取样位置是 x+d，两次读数相减。'),
    (r'h(x)=h_0+x\tan\alpha', '若剖面是平面上的直线，水平每前进一米，竖直方向升高 tan α 米。h₀ 为坐标原点处的高程。'),
    (r'e=\big[h_0+(x+d)\tan\alpha\big]-\big[h_0+x\tan\alpha\big]', '将两个位置分别代入同一条直线。共同的基准高程和起点项相消。'),
    (r'e=d\tan\alpha', '剩下水平偏移与斜率的乘积。斜率无量纲，所以高差与水平偏移都以米计。'),
    (r'e\approx s\cos\theta\tan\alpha', '推广到二维曲面：s 是位移长度，θ 是位移与最陡上坡方向之间的夹角。先投影到该方向，再乘局部斜率。'),
]

