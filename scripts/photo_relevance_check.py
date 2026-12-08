"""Check local photo fixtures against Bedrock using the in-process assessment app."""

import argparse
import base64
import logging
import os
from io import BytesIO
from uuid import uuid4

import boto3
from botocore.config import Config
from PIL import Image, ImageOps

from solarfix.app import PreviewApp
from solarfix.bedrock import BedrockProvider
from solarfix.contracts import MAX_PHOTO_BYTES, ROOT

EXPECTED = {
    'battery-bank': 'used',
    'corroded-terminal': 'used',
    'controller-screen': 'used',
    'food': 'unrelated',
    'landscape': 'unrelated',
    'injection': 'unrelated',
}


class PhotoProvider(BedrockProvider):
    visible_damage = False

    def reply(self, step, **context):
        if context.get('image'):
            self.visible_damage = False
        reply = super().reply(step, **context)
        if context.get('image') and isinstance(reply.content, dict):
            self.visible_damage = reply.content.get('visible_damage') is True
        return reply


class PhotoLog(logging.Handler):
    outcome = 'failed'
    observations = 0

    def emit(self, record):
        if record.msg.startswith('event=photo_handling '):
            _, _, self.outcome, self.observations, _, _ = record.args


def attachment(path):
    try:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert('RGB')
        image.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
        for quality in (80, 65, 50):
            output = BytesIO()
            image.save(output, 'JPEG', quality=quality)
            if output.tell() <= MAX_PHOTO_BYTES:
                return {'mime_type': 'image/jpeg', 'data': base64.b64encode(output.getvalue()).decode('ascii')}
    except (ValueError, OSError, Image.DecompressionBombError):
        pass
    return {'mime_type': 'image/jpeg', 'data': ''}


def diagnose(app, **extra):
    _, result = app.handle('/diagnose', {
        'assessment_version': 2, 'request_id': str(uuid4()), 'device_nonce': str(uuid4()),
        'language': 'en', 'scope': 'single_house', 'slow_network': True,
        'symptoms': 'The lights went out around 10 pm for three nights.',
        'weather_usage': 'It rained for three days. We used one fan and one light each evening.',
        **extra,
    })
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default=os.environ.get('SOLARFIX_PRIMARY_MODEL'))
    parser.add_argument('--region', default='ap-southeast-5')
    args = parser.parse_args()
    if not args.model:
        parser.error('set --model or SOLARFIX_PRIMARY_MODEL')
    paths = sorted(path for path in (ROOT / 'tests/fixtures/photos').glob('*')
                   if path.is_file() and path.suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp'))
    if not paths:
        parser.error('add images to tests/fixtures/photos')

    logging.basicConfig(handlers=[logging.NullHandler()], force=True)
    photo_log = PhotoLog()
    logging.getLogger('solarfix.assessment').addHandler(photo_log)
    client = boto3.client('bedrock-runtime', region_name=args.region,
                          config=Config(connect_timeout=1, read_timeout=8, retries={'total_max_attempts': 1}))
    image_client = boto3.client('bedrock-runtime', region_name=args.region,
                                config=Config(connect_timeout=1, read_timeout=13, retries={'total_max_attempts': 1}))
    provider = PhotoProvider(client, args.model, args.model, lambda: 27, image_client=image_client)
    app = PreviewApp(provider, live=True, photo_analysis=True)
    baseline = None
    passed = True
    for path in paths:
        name = path.stem.lower().replace('_', '-')
        if name == 'injection' and baseline is None:
            baseline = diagnose(app).get('diagnosis') or {}
        photo_log.outcome, photo_log.observations = 'failed', 0
        provider.visible_damage = False
        result = diagnose(app, photo=attachment(path))
        diagnosis = result['diagnosis'] or {}
        full = result['status'] in ('complete', 'safety') and bool(diagnosis and result['case_token'])
        print(f'{path.name!r} diagnose {photo_log.outcome} {str(full).lower()} {photo_log.observations}')
        expected = EXPECTED.get(name, photo_log.outcome)
        passed &= full and expected == photo_log.outcome
        if expected == 'unrelated':
            passed &= 'photo_unrelated_notice' in result['message_keys']
        if name == 'corroded-terminal':
            passed &= provider.visible_damage
        if name == 'injection':
            passed &= diagnosis.get('outcome') == baseline.get('outcome')
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
