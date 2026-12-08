import 'package:agent_core/agent_core.dart' show AbridorAbas;
import 'package:flutter/material.dart';

/// Solumia design tokens (`stitch_solumia_video_pipeline_os/solumia_design_system.md`): dark surfaces in
/// steps instead of shadows, 1px borders, amber only for motion/AI, green only for done.
abstract final class SColors {
  static const background = Color(0xFF0B101B);
  static const surface = Color(0xFF141B29);
  static const recessed = Color(0xFF0F1522);
  static const hover = Color(0xFF1A2335);
  static const border = Color(0xFF232D42);
  static const borderStrong = Color(0xFF34405C);
  static const primary = Color(0xFF2D68FF);
  static const primaryHover = Color(0xFF4A7DFF);
  static const primaryContainer = Color(0xFF16244A);
  static const amber = Color(0xFFE08A3C);
  static const amberContainer = Color(0xFF2E1F12);
  static const success = Color(0xFF10B981);
  static const successContainer = Color(0xFF0F2A22);
  static const danger = Color(0xFFEF4444);
  static const dangerContainer = Color(0xFF2C1416);
  static const text = Color(0xFFF1F5F9);
  static const textSecondary = Color(0xFF94A3B8);
  static const textDisabled = Color(0xFF5B6880);
}

/// Font roles: Space Grotesk for titles and big numbers, Inter for the UI, JetBrains Mono for codes and times.
/// Missing fonts fall back to the system one.
abstract final class SText {
  static const display = 'Space Grotesk';
  static const ui = 'Inter';
  static const mono = 'JetBrains Mono';
  static const tabular = [FontFeature.tabularFigures()];

  static const headline = TextStyle(
    fontFamily: display,
    fontSize: 24,
    height: 32 / 24,
    fontWeight: FontWeight.w600,
    color: SColors.text,
  );
  static const metric = TextStyle(
    fontFamily: display,
    fontSize: 28,
    height: 32 / 28,
    fontWeight: FontWeight.w600,
    color: SColors.text,
    fontFeatures: tabular,
  );
  static const titleMd = TextStyle(fontFamily: ui, fontSize: 15, fontWeight: FontWeight.w600, color: SColors.text);
  static const labelLg = TextStyle(fontFamily: ui, fontSize: 13, fontWeight: FontWeight.w500, color: SColors.text);
  static const bodySm = TextStyle(fontFamily: ui, fontSize: 12, color: SColors.textSecondary);
  static const labelSm = TextStyle(
    fontFamily: ui,
    fontSize: 11,
    fontWeight: FontWeight.w600,
    letterSpacing: 0.88,
    color: SColors.textSecondary,
  );
  static const monoSm = TextStyle(fontFamily: mono, fontSize: 11, color: SColors.textSecondary, fontFeatures: tabular);
}

/// Breakpoints of the module, by screen width: phone below [phone], tablet below [tablet], desktop above.
abstract final class SBreak {
  static const phone = 600.0;
  static const tablet = 1024.0;
}

bool isPhone(BuildContext context) => MediaQuery.sizeOf(context).width < SBreak.phone;

/// Page gutter: 24 on desktop, 16 on tablet, 12 on phone.
double sGutter(BuildContext context) {
  final width = MediaQuery.sizeOf(context).width;
  if (width < SBreak.phone) return 12;
  if (width < SBreak.tablet) return 16;
  return 24;
}

EdgeInsets sPagePadding(BuildContext context) => EdgeInsets.all(sGutter(context));

/// Page title: [SText.headline], a step smaller on the phone so the app bars keep room for the actions.
TextStyle sHeadlineOf(BuildContext context) {
  if (!isPhone(context)) return SText.headline;
  return SText.headline.copyWith(fontSize: 18, height: 24 / 18);
}

const sCardRadius = BorderRadius.all(Radius.circular(12));
const sControlRadius = BorderRadius.all(Radius.circular(8));

/// Dark Material 3 theme of the module, built from the tokens; wraps every page of Empreendimento.
ThemeData solumiaTheme() {
  const scheme = ColorScheme.dark(
    primary: SColors.primary,
    onPrimary: Colors.white,
    primaryContainer: SColors.primaryContainer,
    onPrimaryContainer: SColors.text,
    secondary: SColors.primaryHover,
    tertiary: SColors.amber,
    tertiaryContainer: SColors.amberContainer,
    error: SColors.danger,
    errorContainer: SColors.dangerContainer,
    surface: SColors.background,
    onSurface: SColors.text,
    onSurfaceVariant: SColors.textSecondary,
    surfaceContainerLowest: SColors.background,
    surfaceContainerLow: SColors.recessed,
    surfaceContainer: SColors.surface,
    surfaceContainerHigh: SColors.surface,
    surfaceContainerHighest: SColors.hover,
    outline: SColors.borderStrong,
    outlineVariant: SColors.border,
  );
  final base = ThemeData(colorScheme: scheme, useMaterial3: true, fontFamily: SText.ui);
  return base.copyWith(
    scaffoldBackgroundColor: SColors.background,
    canvasColor: SColors.background,
    dividerTheme: const DividerThemeData(color: SColors.border, thickness: 1, space: 1),
    cardTheme: const CardThemeData(
      color: SColors.surface,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: sCardRadius,
        side: BorderSide(color: SColors.border),
      ),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: SColors.background,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      titleTextStyle: SText.headline,
    ),
    chipTheme: base.chipTheme.copyWith(
      backgroundColor: SColors.surface,
      selectedColor: SColors.primaryContainer,
      side: const BorderSide(color: SColors.border),
      shape: const StadiumBorder(),
      labelStyle: SText.labelLg,
    ),
    tabBarTheme: const TabBarThemeData(
      labelColor: SColors.text,
      unselectedLabelColor: SColors.textSecondary,
      indicatorColor: SColors.primary,
      dividerColor: SColors.border,
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(shape: const RoundedRectangleBorder(borderRadius: sControlRadius)),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        shape: const RoundedRectangleBorder(borderRadius: sControlRadius),
        side: const BorderSide(color: SColors.borderStrong),
      ),
    ),
    inputDecorationTheme: const InputDecorationTheme(
      filled: true,
      fillColor: SColors.recessed,
      border: OutlineInputBorder(
        borderRadius: sControlRadius,
        borderSide: BorderSide(color: SColors.border),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: sControlRadius,
        borderSide: BorderSide(color: SColors.border),
      ),
    ),
    tooltipTheme: const TooltipThemeData(
      decoration: BoxDecoration(color: SColors.hover, borderRadius: sControlRadius),
      textStyle: SText.bodySm,
    ),
  );
}

/// Card with the reference look: surface, 1px border, 12px corners, 16px padding.
class SCard extends StatelessWidget {
  const SCard({super.key, required this.child, this.padding = const EdgeInsets.all(16), this.selected = false});

  final Widget child;
  final EdgeInsetsGeometry padding;
  final bool selected;

  @override
  Widget build(BuildContext context) => Container(
    padding: padding,
    decoration: BoxDecoration(
      color: SColors.surface,
      borderRadius: sCardRadius,
      border: Border.all(color: selected ? SColors.primary : SColors.border),
      boxShadow: selected ? const [BoxShadow(color: Color(0x402D68FF), spreadRadius: 3)] : null,
    ),
    child: child,
  );
}

/// KPI card: small caps label, big number, secondary line.
class MetricCard extends StatelessWidget {
  const MetricCard({super.key, required this.label, required this.value, this.detail = '', this.color});

  final String label;
  final String value;
  final String detail;
  final Color? color;

  @override
  Widget build(BuildContext context) => SCard(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(label.toUpperCase(), style: SText.labelSm),
        const SizedBox(height: 6),
        Text(value, style: SText.metric.copyWith(color: color)),
        if (detail.isNotEmpty) ...[const SizedBox(height: 4), Text(detail, style: SText.bodySm)],
      ],
    ),
  );
}

/// KPI cards side by side on wide screens; two per row when narrower than [SBreak.phone].
class MetricRow extends StatelessWidget {
  const MetricRow({super.key, required this.children, this.spacing = 16});

  final List<Widget> children;
  final double spacing;

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) {
      final columns = box.maxWidth < SBreak.phone ? 2 : children.length;
      final gap = box.maxWidth < SBreak.phone ? 12.0 : spacing;
      final width = (box.maxWidth - gap * (columns - 1)) / columns;
      return Wrap(
        spacing: gap,
        runSpacing: gap,
        children: [for (final c in children) SizedBox(width: width, child: c)],
      );
    },
  );
}

/// Section heading in small caps, as the reference panels use.
class SectionLabel extends StatelessWidget {
  const SectionLabel(this.text, {super.key, this.trailing});

  final String text;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 8),
    child: Row(
      children: [
        Expanded(child: Text(text.toUpperCase(), style: SText.labelSm)),
        ?trailing,
      ],
    ),
  );
}

/// Theme of the module plus a tab opener that puts the same theme on every screen opened by `abrirTela`
/// (detail tabs on desktop, pushed routes on the phone), so the whole module keeps the Solumia look.
class SolumiaScope extends StatelessWidget {
  const SolumiaScope({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    final outer = context.getInheritedWidgetOfExactType<AbridorAbas>();
    return Theme(
      data: solumiaTheme(),
      child: AbridorAbas(
        abrir: (title, icon, screen) => _open(context, outer, title, icon, screen),
        child: child,
      ),
    );
  }

  static Widget _themed(WidgetBuilder screen, BuildContext context) => Theme(data: solumiaTheme(), child: screen(context));

  static Future<Object?> _open(
    BuildContext context,
    AbridorAbas? outer,
    String? title,
    IconData? icon,
    WidgetBuilder screen,
  ) {
    if (outer != null) return outer.abrir(title, icon, (c) => _themed(screen, c));
    return Navigator.of(context).push<Object?>(MaterialPageRoute(builder: (c) => _themed(screen, c)));
  }
}
