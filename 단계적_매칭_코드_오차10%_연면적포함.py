"""
실거래가 - 표제부 단계적 매칭 스크립트
건축년도 + 연면적 + 대지면적을 기준으로 3단계 매칭 수행

작성일: 2026-02-10
"""

import pandas as pd
import numpy as np

# ============================================================================
# 1. 파일 읽기
# ============================================================================
df_silgeo = pd.read_csv('상업업무용_매매__실거래가_20260204104441.csv', encoding='euc-kr')
df_pyoje = pd.read_csv('표제부_20260210093051.csv', encoding='utf-8-sig', low_memory=False)

print("=" * 70)
print("🔄 단계적 매칭 전략 실행")
print("=" * 70)

# ============================================================================
# 2. 데이터 전처리
# ============================================================================
# 표제부: 사용승인일에서 건축년도 추출 (YYYYMMDD -> YYYY)
df_pyoje['건축년도_매칭'] = df_pyoje['사용승인일'].astype(str).str[:4]
df_pyoje['건축년도_매칭'] = pd.to_numeric(df_pyoje['건축년도_매칭'], errors='coerce')

# 실거래가: 데이터 타입 통일 (float로 변환)
df_silgeo['대지면적_float'] = pd.to_numeric(df_silgeo['대지면적(㎡)'], errors='coerce')
df_silgeo['연면적_float'] = pd.to_numeric(df_silgeo['전용/연면적(㎡)'], errors='coerce')
df_silgeo['건축년도_float'] = pd.to_numeric(df_silgeo['건축년도'], errors='coerce')

# 표제부: 데이터 타입 통일
df_pyoje['대지면적_float'] = pd.to_numeric(df_pyoje['대지면적(㎡)'], errors='coerce')
df_pyoje['연면적_float'] = pd.to_numeric(df_pyoje['연면적(㎡)'], errors='coerce')

# 원본 인덱스 추가 (매칭 추적용)
df_silgeo['원본_index'] = df_silgeo.index

# 매칭 결과 저장소: {원본_index: (대지위치, 도로명대지위치, 매칭단계)}
matched_results = {}

# ============================================================================
# 3. 1단계: 정확 매칭 (연면적 + 대지면적 + 건축년도)
# ============================================================================
print("\n📍 1단계: 정확 매칭 (연면적 + 대지면적 + 건축년도)")
print("-" * 70)

# 조건: 연면적, 대지면적, 건축년도가 모두 있는 데이터만
df_step1 = df_silgeo[
    df_silgeo['연면적_float'].notna() & 
    df_silgeo['대지면적_float'].notna() & 
    df_silgeo['건축년도_float'].notna()
].copy()

# Inner Join: 3개 조건 모두 정확히 일치
merged1 = pd.merge(
    df_pyoje[['대지위치', '도로명대지위치', '연면적_float', '대지면적_float', '건축년도_매칭']],
    df_step1[['원본_index', '연면적_float', '대지면적_float', '건축년도_float']],
    left_on=['연면적_float', '대지면적_float', '건축년도_매칭'],
    right_on=['연면적_float', '대지면적_float', '건축년도_float'],
    how='inner'
)

# 매칭 결과 저장
for _, row in merged1.iterrows():
    idx = row['원본_index']
    matched_results[idx] = (row['대지위치'], row['도로명대지위치'], '1단계: 정확매칭')

print(f"✅ 매칭 성공: {len(matched_results)}건")

# ============================================================================
# 4. 2단계: 건축년도 + 연면적 (대지면적 제외)
# ============================================================================
print("\n📍 2단계: 건축년도 + 연면적 (대지면적 조건 제외)")
print("-" * 70)

# 1단계에서 매칭 안된 것만 대상
df_step2 = df_silgeo[
    ~df_silgeo['원본_index'].isin(matched_results.keys()) &
    df_silgeo['연면적_float'].notna() & 
    df_silgeo['건축년도_float'].notna()
].copy()

# Inner Join: 건축년도 + 연면적만 매칭
merged2 = pd.merge(
    df_pyoje[['대지위치', '도로명대지위치', '연면적_float', '건축년도_매칭']],
    df_step2[['원본_index', '연면적_float', '건축년도_float']],
    left_on=['연면적_float', '건축년도_매칭'],
    right_on=['연면적_float', '건축년도_float'],
    how='inner'
)

# 매칭 결과 저장 (중복 방지)
step2_count = 0
for _, row in merged2.iterrows():
    idx = row['원본_index']
    if idx not in matched_results:
        matched_results[idx] = (row['대지위치'], row['도로명대지위치'], '2단계: 건축년도+연면적')
        step2_count += 1

print(f"✅ 추가 매칭: {step2_count}건 (누적: {len(matched_results)}건)")

# ============================================================================
# 5. 3단계: 건축년도 + 연면적 오차범위 ±10% + 대지면적 오차범위 ±10%
# ============================================================================
print("\n📍 3단계: 연면적 & 대지면적 오차범위 ±10% 허용")
print("-" * 70)

# 1,2단계에서 매칭 안된 것만 대상
df_step3 = df_silgeo[
    ~df_silgeo['원본_index'].isin(matched_results.keys()) &
    df_silgeo['연면적_float'].notna() & 
    df_silgeo['대지면적_float'].notna() &
    df_silgeo['건축년도_float'].notna()
].copy()

# 표제부 데이터 준비
df_pyoje_step3 = df_pyoje[
    df_pyoje['연면적_float'].notna() & 
    df_pyoje['대지면적_float'].notna() &
    df_pyoje['건축년도_매칭'].notna()
].copy()

step3_count = 0

# 각 실거래가 행에 대해 오차범위 내 표제부 찾기
for _, silgeo_row in df_step3.iterrows():
    if silgeo_row['원본_index'] in matched_results:
        continue
    
    # 매칭 조건:
    # 1) 건축년도 정확히 일치
    # 2) 연면적 ±10% 범위 내
    # 3) 대지면적 ±10% 범위 내
    candidates = df_pyoje_step3[
        (df_pyoje_step3['건축년도_매칭'] == silgeo_row['건축년도_float']) &
        (df_pyoje_step3['연면적_float'] >= silgeo_row['연면적_float'] * 0.90) &
        (df_pyoje_step3['연면적_float'] <= silgeo_row['연면적_float'] * 1.10) &
        (df_pyoje_step3['대지면적_float'] >= silgeo_row['대지면적_float'] * 0.90) &
        (df_pyoje_step3['대지면적_float'] <= silgeo_row['대지면적_float'] * 1.10)
    ]
    
    if len(candidates) > 0:
        # 여러 후보 중 연면적 + 대지면적 차이가 가장 작은 것 선택
        candidates['연면적차이'] = abs(candidates['연면적_float'] - silgeo_row['연면적_float'])
        candidates['대지면적차이'] = abs(candidates['대지면적_float'] - silgeo_row['대지면적_float'])
        # 정규화된 총 차이 계산 (비율로 계산)
        candidates['연면적차이율'] = candidates['연면적차이'] / silgeo_row['연면적_float']
        candidates['대지면적차이율'] = candidates['대지면적차이'] / silgeo_row['대지면적_float']
        candidates['총차이'] = candidates['연면적차이율'] + candidates['대지면적차이율']
        best_match = candidates.sort_values('총차이').iloc[0]
        
        matched_results[silgeo_row['원본_index']] = (
            best_match['대지위치'], 
            best_match['도로명대지위치'], 
            '3단계: 오차범위±10%'
        )
        step3_count += 1

print(f"✅ 추가 매칭: {step3_count}건 (누적: {len(matched_results)}건)")

# ============================================================================
# 6. 최종 결과 생성 및 업데이트
# ============================================================================
print("\n" + "=" * 70)
print("📊 최종 결과")
print("=" * 70)

# 원본 데이터 복사
result = df_silgeo.copy()

# 매칭 결과를 저장할 임시 컬럼 생성
result['대지위치_표제부'] = None
result['도로명대지위치_표제부'] = None
result['매칭단계'] = '매칭실패'

# 매칭 결과 적용
for idx, (daeji, doromyeong, stage) in matched_results.items():
    result.loc[idx, '대지위치_표제부'] = daeji
    result.loc[idx, '도로명대지위치_표제부'] = doromyeong
    result.loc[idx, '매칭단계'] = stage

# 기존 지번/도로명을 표제부 데이터로 업데이트
# (표제부에 값이 있으면 업데이트, 없으면 기존 값 유지)
result['지번'] = result['대지위치_표제부'].fillna(result['지번'])
result['도로명'] = result['도로명대지위치_표제부'].fillna(result['도로명'])

# 작업용 컬럼 제거
result = result.drop(['원본_index', '대지면적_float', '연면적_float', '건축년도_float'], axis=1)

# ============================================================================
# 7. 결과 저장
# ============================================================================
output_path = '실거래가_단계적매칭.csv'
result.to_csv(output_path, index=False, encoding='utf-8-sig')

print(f"\n✅ 파일 저장 완료: {output_path}")

# ============================================================================
# 8. 통계 출력
# ============================================================================
print(f"\n📈 단계별 매칭 통계:")
print(f"   1단계 (정확매칭): {len([v for v in matched_results.values() if v[2] == '1단계: 정확매칭']):,}건")
print(f"   2단계 (건축년도+연면적): {len([v for v in matched_results.values() if v[2] == '2단계: 건축년도+연면적']):,}건")
print(f"   3단계 (오차범위±10%): {len([v for v in matched_results.values() if v[2] == '3단계: 오차범위±10%']):,}건")
print(f"   {'─' * 50}")
print(f"   총 매칭 성공: {len(matched_results):,}건")
print(f"   매칭 실패: {len(result) - len(matched_results):,}건")
print(f"   전체 매칭률: {len(matched_results)/len(result)*100:.2f}%")

# 단계별 샘플 출력
print(f"\n📝 단계별 매칭 샘플:")
for stage_name in ['1단계: 정확매칭', '2단계: 건축년도+연면적', '3단계: 오차범위±10%']:
    stage_data = result[result['매칭단계'] == stage_name].head(2)
    if len(stage_data) > 0:
        print(f"\n   [{stage_name}]")
        for _, row in stage_data.iterrows():
            print(f"   • {row['시군구']} | {row['지번'][:30]} | 연면적: {row['전용/연면적(㎡)']}㎡")
