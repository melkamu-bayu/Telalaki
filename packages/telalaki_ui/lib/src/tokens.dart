import 'package:flutter/widgets.dart';

/// Colour tokens from DOC-14 §3 [PROPOSED]. Contrast ratios are documented there.
abstract final class TelalakiColors {
  static const primary = Color(0xFF0B6E4F);
  static const primaryPressed = Color(0xFF095C42);
  static const primaryContainer = Color(0xFFE8F5EF);
  static const accent = Color(0xFFF2A900); // never with white text
  static const textPrimary = Color(0xFF1A1A1A);
  static const textSecondary = Color(0xFF5F6368);
  static const surface = Color(0xFFFFFFFF);
  static const surfaceVariant = Color(0xFFF5F6F7);
  static const border = Color(0xFFDADCE0);
  static const success = Color(0xFF1B5E20);
  static const warning = Color(0xFFB54708);
  static const error = Color(0xFFC62828);
  static const info = Color(0xFF0B5394);

  // Dark theme (driver app night use).
  static const darkSurface = Color(0xFF121212);
  static const darkPrimary = Color(0xFF3DDC97);
}

/// Spacing scale (DOC-14 §5): 4-pt base.
abstract final class TelalakiSpacing {
  static const xs = 4.0;
  static const sm = 8.0;
  static const md = 12.0;
  static const lg = 16.0;
  static const xl = 24.0;
  static const xxl = 32.0;
  static const xxxl = 48.0;

  /// Horizontal screen margin on mobile.
  static const screenMargin = 16.0;
}

/// Corner radii (DOC-14 §5).
abstract final class TelalakiRadius {
  static const card = 12.0;
  static const bottomSheetTop = 24.0;
}
