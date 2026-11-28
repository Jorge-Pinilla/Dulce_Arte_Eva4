"""
Lambda: respaldo de Amazon RDS cada 7 horas (ampliación de la Actividad 8).

RDS no permite configurar el backup automático "cada 7 horas" (es diario, dentro
de una ventana). Para esa periodicidad se usa:

    EventBridge Scheduler  --rate(7 hours)-->  esta Lambda  -->  snapshot manual de RDS
                                                           +-->  Amazon SNS (aviso por correo)

Variables de entorno de la Lambda:
    DB_INSTANCE_ID   identificador de la instancia RDS (ej: dulcearte-db)
    SNS_TOPIC_ARN    ARN del tema SNS de alertas
    SNAPSHOTS_A_MANTENER  cuántos snapshots propios conservar (por defecto 8)

Rol de ejecución: en AWS Academy usar LabRole (permite rds:* y sns:Publish).
Runtime: Python 3.12  |  Timeout: 1 minuto
"""
import os
from datetime import datetime, timezone

import boto3

rds = boto3.client('rds')
sns = boto3.client('sns')

PREFIJO = 'dulcearte-cada7h'


def lambda_handler(event, context):
    instancia = os.environ['DB_INSTANCE_ID']
    tema = os.environ.get('SNS_TOPIC_ARN')
    mantener = int(os.environ.get('SNAPSHOTS_A_MANTENER', '8'))

    marca = datetime.now(timezone.utc).strftime('%Y-%m-%d-%H%M')
    snapshot_id = f'{PREFIJO}-{marca}'

    try:
        rds.create_db_snapshot(
            DBSnapshotIdentifier=snapshot_id,
            DBInstanceIdentifier=instancia,
            Tags=[{'Key': 'creado-por', 'Value': 'lambda-respaldo-7h'}],
        )

        # Rotación: borra los snapshots propios más antiguos (los automáticos de RDS no se tocan)
        propios = [
            s for s in rds.describe_db_snapshots(
                DBInstanceIdentifier=instancia, SnapshotType='manual')['DBSnapshots']
            if s['DBSnapshotIdentifier'].startswith(PREFIJO) and s.get('SnapshotCreateTime')
        ]
        propios.sort(key=lambda s: s['SnapshotCreateTime'], reverse=True)
        borrados = []
        for viejo in propios[mantener:]:
            rds.delete_db_snapshot(DBSnapshotIdentifier=viejo['DBSnapshotIdentifier'])
            borrados.append(viejo['DBSnapshotIdentifier'])

        mensaje = f'Snapshot {snapshot_id} iniciado para {instancia}. Eliminados: {borrados or "ninguno"}.'
        asunto = 'Dulce Arte: respaldo RDS OK'
    except Exception as exc:  # noqa: BLE001 - se informa cualquier fallo por SNS
        mensaje = f'ERROR al respaldar {instancia}: {exc}'
        asunto = 'Dulce Arte: FALLÓ el respaldo RDS'

    if tema:
        sns.publish(TopicArn=tema, Subject=asunto, Message=mensaje)
    print(mensaje)
    return {'ok': asunto.endswith('OK'), 'mensaje': mensaje}
