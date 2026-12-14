// Swift 与 C++ 核心的桥接头。
// Xcode 工程设置：Swift Compiler - General > Objective-C Bridging Header
//   指向 $(SRCROOT)/TennisAnalyzer-Bridging-Header.h
// C++ 源文件（core/src/*.cpp）需编入 Target，Header Search Paths 指向
//   $(SRCROOT)/../../core/include
#ifndef TENNIS_ANALYZER_BRIDGING_HEADER_H
#define TENNIS_ANALYZER_BRIDGING_HEADER_H

#include "tennis/c_api.h"

#endif
