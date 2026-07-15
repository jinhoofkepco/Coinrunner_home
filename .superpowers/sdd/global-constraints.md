# Global Constraints (plan 원문 그대로)

- **커밋 금지**: git commit은 사용자가 명시적으로 요청할 때만 한다. 각 태스크는 커밋 없이 검증으로 끝난다. (사용자 정책) ※ 실제로 이 작업 폴더는 git 저장소가 아님.
- 파이프라인 외부 의존성은 **Pillow뿐** (pytest는 개발 전용). rembg 등 추가 금지.
- 게임은 **바닐라 JS ES 모듈**, 외부 라이브러리·빌드 도구·npm 금지.
- 필 파라미터는 전부 **60fps 프레임 단위** (coyote 6, buffer 6, 릴리즈 중력 ×3.0 등 — PIPELINE.md §4의 기본값 그대로).
- 아틀라스 JSON은 PIPELINE.md §3 스키마 **정확히**: `meta{image,size,frameSize,generator}` / `frames[{id,rect{x,y,w,h},pivot{x,y}}]` / `animations{name:{frames,fps,loop}}`. pivot 기본 (0.5, 1.0). 프레임 id는 `<anim>_<n>`.
- 웹뷰 앱은 **webviewtest 검증 패턴만** 이식: 웹뷰 1개 재사용(파괴/재생성·새 채팅 금지), `__androidWtbTurns` 컨테이너 캐시로 최신 turn만 읽기, 사진 첨부 흐름은 이식하지 않음.
- v0.1 표준 시트: **4×4 그리드 16프레임 = idle:4 + run:8 + jump:4** (행 우선), 흰 배경. fps 기본 idle:6, run:10, jump:8. loop는 jump만 false.
- Windows + Python 3.14.4 + Pillow 12.2.0 + adb. 셸 명령은 Git Bash 문법.
