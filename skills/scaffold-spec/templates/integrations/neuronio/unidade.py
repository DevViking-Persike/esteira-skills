"""Unidade numérica local, sem treino implícito."""
import math
from typing import Literal

Ativacao = Literal['sigmoide','tanh','relu','linear']



def calcular_neuronio(entradas: list[float], pesos: list[float], vies: float = 0.0,
                      ativacao: Ativacao = 'sigmoide') -> dict:
    """Calcula um neurônio com parâmetros explícitos. Retorna cada produto, a soma z e a ativação. Pesos manuais geram um escore sem calibração."""
    if len(entradas)!=len(pesos) or not 1<=len(entradas)<=256:
        raise ValueError('Informe de 1 a 256 entradas e o mesmo número de pesos.')
    if not all(isinstance(v,(float,int)) and not isinstance(v,bool) and -1e12<=v<=1e12 for v in [*entradas,*pesos,vies]):
        raise ValueError('Use números finitos com módulo de até 10¹².')
    produtos=[a*b for a,b in zip(entradas,pesos)]
    z=math.fsum([*produtos,vies])
    if ativacao=='sigmoide':
        e=math.exp(-abs(z))
        saida=1/(1+e) if z>=0 else e/(1+e)
    elif ativacao=='tanh':
        saida=math.tanh(z)
    elif ativacao=='relu':
        saida=max(0.,z)
    elif ativacao=='linear':
        saida=z
    else:
        raise ValueError('Ativação inválida.')
    return dict(entradas=entradas,pesos=pesos,produtos=produtos,vies=vies,z=z,
                ativacao=ativacao,saida=saida)
