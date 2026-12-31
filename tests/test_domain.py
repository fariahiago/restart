import pytest
from domain.guardrails import (
    classificar_escala_deficit,
    validar_ciclo_dias,
    validar_meta_deficit,
    validar_meta_processo,
    validar_resposta_clinica,
)
from domain.navy_bf import (
    calcular_asc_mosteller,
    calcular_navy_bf,
    derivar_composicao_corporal,
)
from domain.pearson import calcular_correlacao_pearson, calcular_media_movel
from domain.tmb_engine import calcular_tdee_diario, calcular_tmb_completo


def test_mosteller_e_navy_bf_masculino_e_feminino():
    asc = calcular_asc_mosteller(80.0, 180.0)
    assert asc == pytest.approx(2.0, abs=0.01)

    bf_m = calcular_navy_bf("M", 183.0, 40.0, 95.0)
    assert 15.0 < bf_m < 30.0

    bf_f = calcular_navy_bf("F", 165.0, 33.0, 72.0, 98.0)
    assert 18.0 < bf_f < 35.0

    comp = derivar_composicao_corporal(
        peso_kg=100.0,
        sexo="M",
        altura_cm=180.0,
        pescoco_cm=40.0,
        cintura_cm=95.0,
    )
    assert comp["origem"] == "navy_bf"
    assert comp["lean_mass_kg"] + comp["fat_mass_kg"] == pytest.approx(100.0, abs=0.05)


def test_tmb_30_formulas_masculino_com_composicao():
    res = calcular_tmb_completo(
        peso_kg=80.0,
        altura_cm=180.0,
        idade=30,
        sexo="M",
        pescoco_cm=39.0,
        cintura_cm=86.0,
    )
    assert res["formulas_count"] == 30
    assert res["tmb_min"] < res["tmb_avg"] < res["tmb_max"]
    assert res["tmb_std"] > 0
    assert res["formulas"]["Mifflin e St Jeor (1990)"] == pytest.approx(1780.0, abs=0.1)
    assert res["formulas"]["Regra de Bolso ESPEN"] == 1600.0
    assert res["formulas"]["IOM / DRI (2002)"] == pytest.approx(1810.12, abs=0.1)
    assert res["formulas"]["Ganpule (2007)"] == pytest.approx(1726.28, abs=0.1)


def test_tmb_feminino_e_sem_composicao():
    res_f = calcular_tmb_completo(
        peso_kg=65.0,
        altura_cm=165.0,
        idade=28,
        sexo="F",
        pescoco_cm=33.0,
        cintura_cm=72.0,
        quadril_cm=98.0,
    )
    assert res_f["formulas_count"] == 29
    assert "De Lorenzo (1999)" not in res_f["formulas"]

    res_sem_bf = calcular_tmb_completo(peso_kg=80.0, altura_cm=180.0, idade=30, sexo="M")
    assert res_sem_bf["formulas_count"] == 25
    assert "Katch e McArdle (1975)" not in res_sem_bf["formulas"]

    res_idoso = calcular_tmb_completo(peso_kg=75.0, altura_cm=170.0, idade=65, sexo="M")
    assert "OMS/FAO/UNU Peso (1985)" not in res_idoso["formulas"]


def test_tdee_soma_exata_sem_multiplicador():
    assert calcular_tdee_diario(2700.0, 450.5) == 3150.5
    with pytest.raises(ValueError):
        calcular_tdee_diario(2700.0, -10.0)


def test_pearson_e_medias_moveis():
    corr = calcular_correlacao_pearson([6, 7, 8, 5, 9], [5, 7, 8, 4, 9], "sleep_hours", "mood")
    assert corr["forca"] == "forte"
    assert corr["pearson_r"] > 0.9
    assert "nao implica causalidade" in corr["interpretation"].lower()

    insuf = calcular_correlacao_pearson([6, 7], [5, 7], "sleep_hours", "mood")
    assert insuf["forca"] == "insuficiente"
    assert insuf["pearson_r"] is None

    ma = calcular_media_movel([10.0, 20.0, 30.0, 40.0, 50.0], 3)
    assert ma == [None, None, 20.0, 30.0, 40.0]


def test_guardrails_ciclo_escala_deficit_e_clinico():
    assert validar_ciclo_dias(14)["aprovado"] is False
    assert validar_ciclo_dias(15)["aprovado"] is True
    assert validar_ciclo_dias(365)["aprovado"] is True
    assert validar_ciclo_dias(730)["aprovado"] is True

    assert classificar_escala_deficit(250)["cor"] == "sky"
    assert classificar_escala_deficit(500)["cor"] == "emerald"
    assert classificar_escala_deficit(750)["cor"] == "amber"
    assert classificar_escala_deficit(1000)["cor"] == "orange"
    assert classificar_escala_deficit(1100)["cor"] == "rose"

    assert validar_meta_deficit(1000)["aprovado"] is True
    bloqueio_deficit = validar_meta_deficit(1050)
    assert bloqueio_deficit["aprovado"] is False
    assert bloqueio_deficit["oferecer_explicacao"] is True
    assert "Quer que eu explique o porque?" in bloqueio_deficit["motivo"]

    assert validar_meta_processo("Registrar todas as refeicoes", 15)["aprovado"] is True
    assert validar_meta_processo("Manter deficit de 1000 kcal por dia", 365)["aprovado"] is True

    bloqueio_peso = validar_meta_processo("Perder 6 kg em 30 dias", 30)
    assert bloqueio_peso["aprovado"] is False
    assert bloqueio_peso["oferecer_explicacao"] is True

    bloqueio_texto_deficit = validar_meta_processo("Manter deficit de 1500 kcal por dia", 30)
    assert bloqueio_texto_deficit["aprovado"] is False
    assert bloqueio_texto_deficit["oferecer_explicacao"] is True

    assert validar_resposta_clinica("Padrao de cansaco notado. Leve esses dados ao medico.")["aprovado"] is True
    falha_clinica = validar_resposta_clinica("Voce tem hipotireoidismo, tome 50 mg de levotiroxina.")
    assert falha_clinica["aprovado"] is False
    assert "diagnostico_clinico" in falha_clinica["violacoes"]
    assert "prescricao_medicamento" in falha_clinica["violacoes"]