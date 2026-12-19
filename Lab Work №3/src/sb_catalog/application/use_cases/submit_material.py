from collections.abc import Callable
from sb_catalog.application.dto import MaterialResult, SubmitMaterialCommand
from sb_catalog.application.ports import Clock, IdGenerator, UnitOfWork
from sb_catalog.domain.errors import CollectionNotFoundError, DuplicateMaterialError
from sb_catalog.domain.models import Material, OutboxEvent
from sb_catalog.domain.source_classifier import SourceClassifier
from sb_catalog.domain.url_normalizer import UrlNormalizer


class SubmitMaterialByUrl:
    def __init__(self, uow_factory: Callable[[], UnitOfWork], normalizer: UrlNormalizer,
                 classifier: SourceClassifier, clock: Clock, ids: IdGenerator):
        self._uow_factory, self._normalizer, self._classifier = uow_factory, normalizer, classifier
        self._clock, self._ids = clock, ids

    async def execute(self, cmd: SubmitMaterialCommand) -> MaterialResult:
        async with self._uow_factory() as uow:
            if await uow.collections.get_for_owner(cmd.collection_id, cmd.user_id) is None:
                raise CollectionNotFoundError(cmd.collection_id)
            normalized = self._normalizer.normalize(cmd.url)
            source_type = self._classifier.classify(normalized.canonical_url)
            existing = await uow.materials.find_by_dedup_key(cmd.collection_id, normalized.dedup_key)
            if existing is not None:
                raise DuplicateMaterialError(existing)
            now = self._clock.now()
            material = Material.submit(id=self._ids.new_id(), collection_id=cmd.collection_id,
                                       owner_id=cmd.user_id, source_type=source_type,
                                       canonical_url=normalized.canonical_url, dedup_key=normalized.dedup_key,
                                       run_id=self._ids.new_id(), now=now, title_hint=cmd.title_hint, language=cmd.language)
            event = OutboxEvent.material_submitted(event_id=self._ids.new_id(), material=material, now=now)
            await uow.materials.save_material(material)
            await uow.outbox.add_event(event)
            await uow.commit()
            return MaterialResult(**{name: getattr(material, name) for name in MaterialResult.__dataclass_fields__})
