# Notepad–Notion Bridge

급할 때는 Windows 메모장에, 정리할 때는 Notion에. 원하는 메모를 선택해서 단축키를 누르면 통합 데이터베이스로 보낼 수 있는 오픈소스 도구입니다.

[English](README.md)

## 기능

- Ctrl+Alt+N: 선택 영역 가져오기
- Ctrl+Alt+M: 현재 편집 중인 탭 전체 가져오기
- 로컬 키워드 기반 자동 분류, 제목 추천, 수정 가능한 미리보기
- 사용자가 등록 버튼을 눌렀을 때만 Notion API 호출
- 비밀번호·토큰·개인정보 형태 감지 및 등록 차단(완벽한 탐지는 아님)
- Windows DPAPI로 Notion 연결 토큰 암호화 저장
- 동일 본문을 이전에 등록한 경우 중복 경고
- 메모장 접근성 읽기 오류 발생 시 Ctrl+C 호환 모드 제공

## 처음 사용하는 방법

1. ZIP 압축 해제 후 `Start.cmd`를 실행합니다. Windows 11과 Python 3.10 이상이 필요합니다. 별도의 pip 라이브러리는 설치하지 않아도 됩니다.
2. Notion에서 통합 메모용 데이터베이스를 생성하거나 이미 사용 중인 데이터베이스를 선택합니다. 제목 속성은 필수입니다.
3. [Notion Developer Portal](https://app.notion.com/developers/connections)에서 내부 API token 연결을 만들고 읽기 및 등록 권한(Read content, Insert content)을 부여합니다. 연결의 Content access에서는 메모 데이터베이스만 선택합니다.
4. 프로그램의 Notion 연결 설정에서 데이터베이스 링크 또는 data source ID와 API 토큰을 입력합니다. 토큰은 프로그램에만 입력하고 채팅이나 공개 저장소에 공유하지 않습니다.
5. 메모장에 일반 텍스트를 적고 일부를 선택한 뒤 Ctrl+Alt+N을 누릅니다. 제목과 분류를 확인하고 Notion에 등록 버튼을 누릅니다.

권장 카테고리: 프로젝트, 학업, 커리어, 지식, 아이디어, 재정, 일상, 보관, 미분류. 영문 옵션(Projects, University, Career, Knowledge, Ideas, Finance, Daily, Archive, Inbox)도 인식합니다.

## 사용자 분류 규칙

`rules.example.json`을 복사해 `rules.local.json`으로 저장하고 프로젝트명이나 카테고리별 키워드를 추가한 뒤 프로그램을 다시 시작하세요. 해당 파일은 Git에서 제외됩니다.

## 주의 사항

- Windows 메모장의 내용을 자동으로 검색하거나 동기화하지 않습니다.
- Ctrl+C 호환 모드는 직접 켜야 하며 선택 내용이 Windows 클립보드 기록이나 장치 간 동기화에 남을 수 있습니다. 개인정보가 포함된 메모에는 사용하지 마세요.
- Notion에 이미 존재하는 항목 전체를 조회해 중복 검사를 수행하는 것은 아닙니다. 프로그램에서 이전에 성공적으로 등록한 동일 본문만 중복 경고합니다.
- 등록 실패 시 동일 메모가 이미 생성되어 있을 수 있으므로 Inbox를 확인한 후 다시 시도합니다.
- Windows GUI 연동은 실제 Windows 환경에서 확인해야 합니다. 자동화 테스트는 로컬 분류 및 모의 입력·복원 흐름 등을 검증합니다.

## 기여

`python -m unittest discover -v`로 테스트를 실행할 수 있습니다. 이슈·PR에는 실제 토큰, 메모, 데이터베이스 ID를 포함하지 마세요.

[MIT License](LICENSE)
